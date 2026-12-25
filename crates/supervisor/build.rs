fn main(){
    let out=std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap()).join("catalog.json");
    let catalog=std::path::Path::new("../../build/runtime-catalog.json");
    println!("cargo:rerun-if-changed={}",catalog.display());
    if catalog.exists(){std::fs::copy(catalog,out).unwrap();}
    else{std::fs::write(out,"{}").unwrap();}
}
