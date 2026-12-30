// Casca desktop da Flora (Rust/Tauri v2): janela nativa (WebView2) + bandeja + gerencia o processo Python.
// A interface é a mesma web local (http://127.0.0.1:8787); nada é duplicado.
//  - instância única (abrir de novo só traz a janela)
//  - vigia o backend e o reinicia se cair (com espera crescente)
//  - bandeja: abrir, modo mini, fixar no topo, parar de falar, reiniciar, abrir pasta de dados, sair
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, LogicalSize, Manager, RunEvent, WindowEvent};

const PORT: u16 = 8787;

struct Backend {
    child: Mutex<Option<Child>>,
    quitting: AtomicBool,
    mini: AtomicBool,
}

/// Sobe a pasta a partir do .exe até achar a instalação (pasta com `flora/__init__.py`).
fn install_root() -> PathBuf {
    let exe = std::env::current_exe().unwrap_or_default();
    let mut dir = exe.parent().map(|p| p.to_path_buf()).unwrap_or_default();
    for _ in 0..6 {
        if dir.join("flora").join("__init__.py").exists() {
            return dir;
        }
        match dir.parent() {
            Some(p) => dir = p.to_path_buf(),
            None => break,
        }
    }
    std::env::current_dir().unwrap_or_default()
}

fn backend_running() -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], PORT));
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

/// POST minúsculo em 127.0.0.1 (sem dependências). Devolve o código HTTP, se houver.
fn http_post(path: &str) -> Option<u16> {
    let addr = SocketAddr::from(([127, 0, 0, 1], PORT));
    let mut s = TcpStream::connect_timeout(&addr, Duration::from_millis(800)).ok()?;
    s.set_read_timeout(Some(Duration::from_secs(3))).ok()?;
    let req = format!(
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    );
    s.write_all(req.as_bytes()).ok()?;
    let mut buf = String::new();
    let _ = s.read_to_string(&mut buf);
    buf.split_whitespace().nth(1)?.parse().ok()
}

/// Inicia `python -m flora --headless --no-tray` sem janela de console.
fn spawn_backend() -> Option<Child> {
    if backend_running() {
        return None; // já existe uma Flora rodando
    }
    let root = install_root();
    let py = if cfg!(windows) {
        let w = root.join("venv").join("Scripts").join("pythonw.exe");
        if w.exists() { w } else { PathBuf::from("pythonw") }
    } else {
        let p = root.join("venv").join("bin").join("python");
        if p.exists() { p } else { PathBuf::from("python3") }
    };
    let mut cmd = Command::new(py);
    cmd.args(["-m", "flora", "--headless", "--no-tray"]).current_dir(&root);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    cmd.spawn().ok()
}

fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

fn kill_backend(app: &AppHandle) {
    if let Some(state) = app.try_state::<Backend>() {
        if let Some(mut child) = state.child.lock().unwrap().take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn restart_backend(app: &AppHandle) {
    // pede para a Flora se reiniciar sozinha; se não responder, mata e sobe de novo
    if http_post("/api/restart").is_some() {
        return;
    }
    kill_backend(app);
    if let Some(state) = app.try_state::<Backend>() {
        *state.child.lock().unwrap() = spawn_backend();
    }
}

fn open_data_dir() {
    let dir = install_root().join("data");
    let _ = std::fs::create_dir_all(&dir);
    #[cfg(windows)]
    let _ = Command::new("explorer").arg(&dir).spawn();
    #[cfg(target_os = "macos")]
    let _ = Command::new("open").arg(&dir).spawn();
    #[cfg(all(unix, not(target_os = "macos")))]
    let _ = Command::new("xdg-open").arg(&dir).spawn();
}

fn set_mini(app: &AppHandle, on: bool) {
    if let Some(w) = app.get_webview_window("main") {
        if on {
            let _ = w.set_size(LogicalSize::new(400.0, 660.0));
            let _ = w.set_always_on_top(true);
        } else {
            let _ = w.set_size(LogicalSize::new(1100.0, 760.0));
            let _ = w.set_always_on_top(false);
        }
        let _ = w.show();
        let _ = w.set_focus();
    }
    if let Some(st) = app.try_state::<Backend>() {
        st.mini.store(on, Ordering::SeqCst);
    }
}

/// Vigia o backend: se o processo que NÓS iniciamos morrer, sobe de novo (espera 2s, 4s, 8s… até 30s).
fn watchdog(app: AppHandle) {
    std::thread::spawn(move || {
        let mut wait = 2u64;
        let mut last_ok = Instant::now();
        loop {
            std::thread::sleep(Duration::from_secs(3));
            let Some(st) = app.try_state::<Backend>() else { continue };
            if st.quitting.load(Ordering::SeqCst) {
                break;
            }
            let died = {
                let mut g = st.child.lock().unwrap();
                match g.as_mut() {
                    Some(c) => matches!(c.try_wait(), Ok(Some(_))),
                    None => false,
                }
            };
            if died {
                std::thread::sleep(Duration::from_secs(wait));
                *st.child.lock().unwrap() = spawn_backend();
                wait = (wait * 2).min(30);
            } else if last_ok.elapsed() > Duration::from_secs(60) {
                wait = 2;
                last_ok = Instant::now();
            }
        }
    });
}

fn main() {
    let app = tauri::Builder::default()
        // Abrir o programa uma segunda vez só traz a janela da primeira.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show_main(app)))
        .setup(|app| {
            let child = spawn_backend();
            app.manage(Backend {
                child: Mutex::new(child),
                quitting: AtomicBool::new(false),
                mini: AtomicBool::new(false),
            });

            let open = MenuItem::with_id(app, "open", "Abrir Flora", true, None::<&str>)?;
            let mini = CheckMenuItem::with_id(app, "mini", "Modo mini (fixa no topo)", true, false, None::<&str>)?;
            let shush = MenuItem::with_id(app, "shush", "Parar de falar", true, None::<&str>)?;
            let restart = MenuItem::with_id(app, "restart", "Reiniciar Flora", true, None::<&str>)?;
            let data = MenuItem::with_id(app, "data", "Abrir pasta de dados", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Sair", true, None::<&str>)?;
            let sep1 = PredefinedMenuItem::separator(app)?;
            let sep2 = PredefinedMenuItem::separator(app)?;
            let menu = Menu::with_items(app, &[&open, &mini, &shush, &sep1, &restart, &data, &sep2, &quit])?;

            let mini_item = Arc::new(mini);
            let mini_for_menu = mini_item.clone();
            let mut tray = TrayIconBuilder::new()
                .tooltip("Flora")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => show_main(app),
                    "mini" => {
                        let on = mini_for_menu.is_checked().unwrap_or(false);
                        set_mini(app, on);
                    }
                    "shush" => {
                        let _ = http_post("/api/stop_speaking");
                    }
                    "restart" => restart_backend(app),
                    "data" => open_data_dir(),
                    "quit" => {
                        if let Some(st) = app.try_state::<Backend>() {
                            st.quitting.store(true, Ordering::SeqCst);
                        }
                        kill_backend(app);
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        show_main(tray.app_handle());
                    }
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;
            watchdog(app.handle().clone());
            Ok(())
        })
        // Fechar a janela só esconde (a Flora continua na bandeja); "Sair" encerra tudo.
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let _ = window.hide();
                api.prevent_close();
            }
        })
        .build(tauri::generate_context!())
        .expect("erro ao criar a aplicação Tauri");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(st) = handle.try_state::<Backend>() {
                st.quitting.store(true, Ordering::SeqCst);
            }
            kill_backend(handle);
        }
    });
}
