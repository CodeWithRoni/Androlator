use super::*;
pub const IMAGE:&str="system-images/android-33/default/x86_64";
pub fn image_ready(root:&Path)->bool {
    let img=root.join(IMAGE);
    ["system.img","ramdisk.img","userdata.img"].iter().all(|f|img.join(f).is_file())
        && ["kernel-ranchu","kernel-ranchu-64"].iter().any(|f|img.join(f).is_file())
}
pub fn prepare(home:&Path,id:i64,tablet:bool)->Result<String>{
    let name=format!("Androlator_{id}");
    let data=home.join(format!("{name}.avd"));
    fs::create_dir_all(&data)?;
    let (w,h,dpi)=if tablet {(1920,1200,240)}else{(720,1280,320)};
    let cfg=format!("AvdId={name}\navd.ini.displayname={name}\nabi.type=x86_64\nhw.cpu.arch=x86_64\nimage.sysdir.1={IMAGE}/\ntag.id=default\ntag.display=Default\nhw.keyboard=yes\nhw.gpu.enabled=yes\nhw.lcd.width={w}\nhw.lcd.height={h}\nhw.lcd.density={dpi}\ndisk.dataPartition.size=6G\n");
    let config=data.join("config.ini");
    if !config.exists(){fs::write(config,cfg)?;}
    fs::write(home.join(format!("{name}.ini")),format!("avd.ini.encoding=UTF-8\npath={}\ntarget=android-33\n",data.display()))?;
    Ok(name)
}
