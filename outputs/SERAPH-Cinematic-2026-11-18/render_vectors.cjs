const fs = require('fs');
const path = require('path');
process.env.FONTCONFIG_FILE=path.join(__dirname,'assets','fonts.conf');
const sharp = require('C:/Users/Arlop/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/sharp');
const dir=path.join(__dirname,'assets');
(async()=>{
 for(const name of fs.readdirSync(dir).filter(n=>n.endsWith('.svg'))){
  const data=fs.readFileSync(path.join(dir,name));
  await sharp(data,{density:216}).png().toFile(path.join(dir,name.replace('.svg','.png')));
  console.log(name);
 }
})();
