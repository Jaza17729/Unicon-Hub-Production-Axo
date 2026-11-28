import {defineConfig} from 'vite';
import {resolve} from 'node:path';
import {cpSync,copyFileSync} from 'node:fs';
function connectedEntries(server){server.middlewares.use((req,res,next)=>{
  let path;try{path=decodeURIComponent((req.url||'').split('?')[0]);}catch{res.statusCode=400;res.end();return;}
  if(path.includes('.offline-archive')){res.statusCode=403;res.end('Offline source archive is not served');return;}
  if(path==='/Axo.html'||path==='/maestro.html'){res.statusCode=302;res.setHeader('Location',path==='/Axo.html'?'/app.html':'/teacher.html');res.end();return;}next();
});}
export default defineConfig({
  plugins:[{name:'connected-entrypoints',configureServer:connectedEntries,configurePreviewServer:connectedEntries,
    writeBundle(){const root=import.meta.dirname;cpSync(resolve(root,'mascots'),resolve(root,'dist/mascots'),{recursive:true});copyFileSync(resolve(root,'dist/app.html'),resolve(root,'dist/Axo.html'));copyFileSync(resolve(root,'dist/teacher.html'),resolve(root,'dist/maestro.html'));}}],
  server:{fs:{deny:['**/.offline-archive/**','**/Axo.html','**/maestro.html','**/.env','**/.env.*']}},
  build:{rollupOptions:{input:{index:resolve(import.meta.dirname,'index.html'),student:resolve(import.meta.dirname,'app.html'),teacher:resolve(import.meta.dirname,'teacher.html')}}}
});
