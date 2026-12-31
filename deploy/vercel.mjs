import {mkdir,readFile,writeFile,copyFile} from 'node:fs/promises'
const origin=process.env.API_ORIGIN
if (!origin || new URL(origin).origin!==origin || !/^https:\/\/[a-z0-9.-]+$/.test(origin)) {
  throw Error("Set API_ORIGIN to an HTTPS backend origin, without a path or trailing slash")
}
const dest="frontend/dist/"
const src="src/ai_agent/static/"
await mkdir(dest,{recursive:true})
for (const file of ["app.js","app.css","assistant.js","assistant.css"]) {
  await copyFile(src+file,dest+file)
}
for (const file of ["index.html","assistant.html"]) {
  const html=await readFile(src+file,"utf8")
  const config='<meta name="relay-live" content="true"><meta name="relay-api" content="'+origin+'">'
  await writeFile(dest+file,html.replace("<head>","<head>"+config))
}
