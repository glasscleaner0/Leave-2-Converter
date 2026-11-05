// SPDX-License-Identifier: GPL-3.0-only
use leave2_xex::{crypto,files,pe,xex::Header};
use serde::Deserialize;
use sha2::{Digest,Sha256};
use sha1::Sha1;
use std::{env,fs,path::Path};
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
struct Edit{offset:usize,data_hex:String}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
struct Recipe{schema_version:u32,input_image_sha256:String,output_image_sha256:String,edits:Vec<Edit>,page_words:Vec<u32>,basic_blocks:Vec<(u32,u32)>}
fn hash(b:&[u8])->String{format!("{:x}",Sha256::digest(b))}
fn run()->Result<serde_json::Value,String>{
 let a:Vec<_>=env::args_os().collect();if a.len()!=4{return Err("Use: l2c-loader-image-editor UPDATED_XEX RECIPE NEW_XEX".into())}
 let input=files::read(Path::new(&a[1])).map_err(|e|format!("{e:?}"))?;
 let p=Path::new(&a[2]);if fs::metadata(p).map_err(|e|e.to_string())?.len()>4*1024*1024{return Err("Recipe exceeds 4 MiB".into())}
 let recipe:Recipe=serde_json::from_slice(&fs::read(p).map_err(|e|e.to_string())?).map_err(|e|e.to_string())?;
 if recipe.schema_version!=1||recipe.edits.len()>100000||recipe.page_words.len()>8192{return Err("Unsupported recipe or excessive edits".into())}
 let x=Header::parse(&input).map_err(|e|format!("{e:?}"))?;
 let mut image=x.decode(&input,&crypto::RETAIL_KEY).map_err(|e|format!("{e:?}"))?;
 if hash(&image)!=recipe.input_image_sha256{return Err("Updated image differs from the independently pinned source".into())}
 let mut end=0;let mut edited=0;
 for e in &recipe.edits{
  if e.data_hex.len()%2!=0||e.data_hex.len()>2*1024*1024{return Err("Invalid literal length".into())}
  let data:Vec<u8>=(0..e.data_hex.len()).step_by(2).map(|p|u8::from_str_radix(&e.data_hex[p..p+2],16).map_err(|_|"Invalid hex".to_string())).collect::<Result<_,_>>()?;
  let last=e.offset.checked_add(data.len()).ok_or("Edit overflow")?;
  if e.offset<end||last>image.len(){return Err("Overlapping or out-of-range image edits".into())}
  image[e.offset..last].copy_from_slice(&data);end=last;edited+=data.len();
 }
 if hash(&image)!=recipe.output_image_sha256{return Err("Loader-edited image differs from its verified target".into())}
 pe::validate(&image).map_err(|e|format!("{e:?}"))?;
 let mut header=input[..x.body_offset].to_vec();let sec=x.security_offset;
 let size=8+8*recipe.basic_blocks.len();
 if recipe.basic_blocks.is_empty()||size>x.format_size{return Err("Loader storage layout exceeds the existing format-header space".into())}
 let fp=x.format_offset;header[fp..fp+4].copy_from_slice(&(size as u32).to_be_bytes());
 for(i,(data,zero))in recipe.basic_blocks.iter().enumerate(){
  header[fp+8+i*8..fp+12+i*8].copy_from_slice(&data.to_be_bytes());header[fp+12+i*8..fp+16+i*8].copy_from_slice(&zero.to_be_bytes());
 }
 let n=u32::from_be_bytes(header[sec+0x180..sec+0x184].try_into().unwrap())as usize;
 if n!=recipe.page_words.len(){return Err("Page-descriptor count changed".into())}
 for(i,w)in recipe.page_words.iter().enumerate(){
  let p=sec+0x184+24*i;let old=u32::from_be_bytes(header[p..p+4].try_into().unwrap());
  if old>>4!=w>>4{return Err("Loader recipe changes page allocation".into())}
  header[p..p+4].copy_from_slice(&w.to_be_bytes());
 }
 x.rebuild_pages(&mut header,&image).map_err(|e|format!("{e:?}"))?;
 header[sec+8..sec+264].fill(0);
 let mut h=Sha1::new();h.update(&header[sec+0x17c..x.body_offset]);h.update(&header[..sec+8]);header[sec+0x164..sec+0x178].copy_from_slice(&h.finalize());
 let rebuilt=Header::parse(&header).map_err(|e|format!("{e:?}"))?;
 let output=rebuilt.encode(&header,&image,&crypto::RETAIL_KEY).map_err(|e|format!("{e:?}"))?;
 let y=Header::parse(&output).map_err(|e|format!("{e:?}"))?;
 if y.decode(&output,&crypto::RETAIL_KEY).map_err(|e|format!("{e:?}"))?!=image{return Err("Output image readback differs".into())}
 files::publish(Path::new(&a[3]),&output).map_err(|e|format!("{e:?}"))?;
 Ok(serde_json::json!({"schema_version":1,"status":"ok","tool_version":"0.1.0","output_sha256":hash(&output),"output_image_sha256":hash(&image),"image_verified":true,"edited_bytes":edited,"publisher_signature_verified":false}))
}
fn main(){match run(){Ok(v)=>println!("{v}"),Err(e)=>{println!("{}",serde_json::json!({"schema_version":1,"status":"error","error":e}));std::process::exit(1)}}}
