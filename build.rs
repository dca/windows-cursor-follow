//! 把 assets/cat/<動作>/*.png 全部嵌進執行檔。
use std::{env, fmt::Write, fs, path::Path};

fn main() {
    let root = Path::new(&env::var("CARGO_MANIFEST_DIR").unwrap()).join("assets/cat");
    println!("cargo:rerun-if-changed={}", root.display());
    let mut code = String::from("&[\n");
    for dir in sorted(&root) {
        // preview/ 只是給人看的預覽圖
        if !dir.is_dir() || dir.ends_with("preview") {
            continue;
        }
        for file in sorted(&dir) {
            if file.extension().is_some_and(|e| e == "png") {
                let name = format!("{}/{}", file_name(&dir), file_name(&file));
                writeln!(code, "({name:?}, include_bytes!({:?})),", file.display().to_string()).unwrap();
            }
        }
    }
    code.push(']');
    fs::write(Path::new(&env::var("OUT_DIR").unwrap()).join("frames.rs"), code).unwrap();
}

fn sorted(dir: &Path) -> Vec<std::path::PathBuf> {
    let mut paths: Vec<_> = fs::read_dir(dir).unwrap().map(|e| e.unwrap().path()).collect();
    paths.sort();
    paths
}

fn file_name(path: &Path) -> &str {
    path.file_name().unwrap().to_str().unwrap()
}
