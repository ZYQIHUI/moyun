#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::{Manager, WebviewWindowBuilder, WindowEvent};
use std::sync::Mutex;
#[cfg(not(debug_assertions))]
use std::time::Duration;
#[cfg(not(debug_assertions))]
use std::collections::HashMap;
#[cfg(not(debug_assertions))]
use std::net::TcpListener;
#[cfg(not(debug_assertions))]
use std::path::PathBuf;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

/// Holds the sidecar child process for cleanup on window close.
struct SidecarState {
    child: Mutex<Option<std::process::Child>>,
    pid: Mutex<Option<u32>>,
}

// ─── Port utilities (production only) ────────────────────────────

/// Find an available port starting from `start`, scanning up to 100 ports.
#[cfg(not(debug_assertions))]
fn find_available_port(start: u16) -> u16 {
    for port in start..start + 100 {
        if TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return port;
        }
    }
    start
}

/// On Windows, kill whatever process is listening on the given port.
#[cfg(not(debug_assertions))]
fn kill_process_on_port(port: u16) {
    #[cfg(target_os = "windows")]
    {
        let output = std::process::Command::new("cmd")
            .args(["/C", &format!(
                "for /f \"tokens=5\" %a in ('netstat -ano ^| findstr :{} ^| findstr LISTENING') do @echo %a",
                port
            )])
            .output();

        if let Ok(out) = output {
            let stdout = String::from_utf8_lossy(&out.stdout);
            for line in stdout.lines() {
                let pid = line.trim();
                if !pid.is_empty() && pid.chars().all(|c| c.is_ascii_digit()) {
                    let _ = std::process::Command::new("taskkill")
                        .args(["/F", "/T", "/PID", pid])
                        .creation_flags(0x08000000)
                        .output();
                    println!("[tauri] Killed orphan PID {} on port {}", pid, port);
                }
            }
        }
    }
}

/// Force-kill the process tree for a given PID (Windows only).
fn force_kill_pid(pid: u32) {
    #[cfg(target_os = "windows")]
    {
        let _ = std::process::Command::new("taskkill")
            .args(["/F", "/T", "/PID", &pid.to_string()])
            .creation_flags(0x08000000)
            .output();
        println!("[tauri] Force-killed process tree for PID {}", pid);
    }
}

// ─── .env utilities (production only) ────────────────────────────

#[cfg(not(debug_assertions))]
fn read_dotenv(path: &std::path::Path) -> HashMap<String, String> {
    let mut vars = HashMap::new();
    if let Ok(contents) = std::fs::read_to_string(path) {
        for line in contents.lines() {
            let line = line.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            if let Some((key, value)) = line.split_once('=') {
                let key = key.trim().to_string();
                let value = value.trim().trim_matches('"').trim_matches('\'').to_string();
                if !key.is_empty() {
                    vars.insert(key, value);
                }
            }
        }
    }
    vars
}

#[cfg(not(debug_assertions))]
fn find_dotenv() -> Option<PathBuf> {
    let candidates = vec![
        std::env::current_exe().ok().map(|p| p.parent().unwrap().join(".env")),
        std::env::current_exe().ok().map(|p| p.parent().unwrap().join("sidecar").join(".env")),
        std::env::current_dir().ok().map(|p| p.join(".env")),
        std::env::current_dir().ok().and_then(|p| p.parent().map(|pp| pp.join(".env"))),
    ];
    for candidate in candidates.into_iter().flatten() {
        if candidate.exists() {
            println!("[tauri] Found .env at {:?}", candidate);
            return Some(candidate);
        }
    }
    println!("[tauri] WARNING: .env not found");
    None
}

// ─── Production-only: spawn sidecar + splash + health check ──────

#[cfg(not(debug_assertions))]
fn setup_production(app: &tauri::AppHandle, handle: tauri::AppHandle) {
    use url::Url;

    let port = find_available_port(8000);
    println!("[tauri] Using port {}", port);

    // Clean up orphaned processes
    kill_process_on_port(port);
    if port == 8000 {
        std::thread::sleep(Duration::from_millis(500));
    }

    // Create splash window
    let splash = WebviewWindowBuilder::new(
        app, "splash",
        tauri::WebviewUrl::External(Url::parse("about:blank").unwrap()),
    )
    .title("墨韵 Coding Agent")
    .inner_size(400.0, 280.0)
    .resizable(false)
    .center()
    .decorations(false)
    .focused(true)
    .build()
    .expect("failed to create splash window");

    if let Ok(resource_dir) = app.path().resource_dir() {
        let splash_path = resource_dir.join("splash.html");
        if splash_path.exists() {
            if let Ok(url) = Url::from_file_path(&splash_path) {
                let _ = splash.navigate(url);
            }
        } else {
            println!("[tauri] WARNING: splash.html not found at {:?}", splash_path);
        }
    }

    // Read .env and inject SERVER_PORT
    let mut env_vars = find_dotenv()
        .map(|p| read_dotenv(&p))
        .unwrap_or_default();
    env_vars.insert("SERVER_PORT".to_string(), port.to_string());

    // Spawn sidecar
    let exe_dir = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|pp| pp.to_path_buf()))
        .unwrap_or_default();

    let sidecar_path = {
        let platform_name = "server-x86_64-pc-windows-msvc.exe";
        let p1 = exe_dir.join(platform_name);
        let p2 = exe_dir.join("server.exe");
        if p1.exists() { p1 } else if p2.exists() { p2 } else { p1 }
    };
    println!("[tauri] Sidecar path: {:?}", sidecar_path);

    let mut sidecar_cmd = std::process::Command::new(&sidecar_path);
    for (key, value) in &env_vars {
        sidecar_cmd.env(key, value);
    }
    sidecar_cmd
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());

    #[cfg(target_os = "windows")]
    sidecar_cmd.creation_flags(0x00000200); // CREATE_NEW_PROCESS_GROUP

    let mut child = sidecar_cmd.spawn().expect("failed to spawn sidecar");
    let sidecar_pid = child.id();
    println!("[tauri] Sidecar spawned with PID {}", sidecar_pid);

    let stdout_rx = child.stdout.take();
    let stderr_rx = child.stderr.take();

    app.manage(SidecarState {
        child: Mutex::new(Some(child)),
        pid: Mutex::new(Some(sidecar_pid)),
    });

    // Health-check loop → create main window
    tauri::async_runtime::spawn(async move {
        let base_url = format!("http://localhost:{}", port);
        let ping_url = format!("{}/api/ping", base_url);
        let max_attempts = 60; // 30s max

        for i in 0..max_attempts {
            if let Ok(resp) = reqwest::get(&ping_url).await {
                if resp.status().is_success() {
                    println!("[tauri] Backend ready after {}ms", (i + 1) * 500);
                    break;
                }
            }
            tokio::time::sleep(Duration::from_millis(500)).await;
        }

        let main_url = format!("{}/", base_url);
        let _main_window = WebviewWindowBuilder::new(
            &handle, "main",
            tauri::WebviewUrl::External(main_url.parse().unwrap()),
        )
        .title("墨韵 Coding Agent")
        .inner_size(1280.0, 800.0)
        .min_inner_size(960.0, 600.0)
        .resizable(true)
        .visible(true)
        .focused(true)
        .build()
        .expect("failed to create main window");

        // Close splash
        if let Some(splash_win) = handle.get_webview_window("splash") {
            let _ = splash_win.hide();
            let _ = splash_win.close();
        }
    });

    // Forward sidecar stdout/stderr
    tauri::async_runtime::spawn(async move {
        use std::io::BufRead;
        if let Some(stdout) = stdout_rx {
            std::thread::spawn(move || {
                let reader = std::io::BufReader::new(stdout);
                for line in reader.lines().map_while(|l| l.ok()) {
                    println!("[sidecar] {}", line);
                }
            });
        }
        if let Some(stderr) = stderr_rx {
            std::thread::spawn(move || {
                let reader = std::io::BufReader::new(stderr);
                for line in reader.lines().map_while(|l| l.ok()) {
                    eprintln!("[sidecar] {}", line);
                }
            });
        }
    });
}

// ─── Dev mode: skip sidecar, load from Vite dev server ───────────

#[cfg(debug_assertions)]
fn setup_development(handle: tauri::AppHandle) {
    println!("[tauri] DEV mode — loading from Vite dev server at http://localhost:3000");
    println!("[tauri] Make sure `python start.py` is running in another terminal");

    let _main_window = WebviewWindowBuilder::new(
        &handle, "main",
        tauri::WebviewUrl::External("http://localhost:3000".parse().unwrap()),
    )
    .title("墨韵 Coding Agent (Dev)")
    .inner_size(1280.0, 800.0)
    .min_inner_size(960.0, 600.0)
    .resizable(true)
    .visible(true)
    .focused(true)
    .build()
    .expect("failed to create dev main window");
}

// ─── Main ────────────────────────────────────────────────────────

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let handle = app.handle().clone();

            #[cfg(not(debug_assertions))]
            setup_production(app.handle(), handle);

            #[cfg(debug_assertions)]
            setup_development(handle);

            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::Destroyed = event {
                let label = window.label();
                if label == "main" {
                    // Kill sidecar child process (only exists in production)
                    if let Some(state) = window.try_state::<SidecarState>() {
                        if let Ok(mut guard) = state.inner().child.lock() {
                            if let Some(mut child) = guard.take() {
                                let _ = child.kill();
                                let _ = child.wait();
                                println!("[tauri] Sidecar killed on window close");
                            }
                        }
                        if let Ok(guard) = state.inner().pid.lock() {
                            if let Some(pid) = *guard {
                                force_kill_pid(pid);
                            }
                        }
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
