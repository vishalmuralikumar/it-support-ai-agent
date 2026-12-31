import {chromium} from "playwright-core"
import {readFileSync} from "node:fs"
import assert from "node:assert/strict"
const {url,owner,agent}=JSON.parse(readFileSync(0,"utf8"))
const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge'})
try{
 for(const token of [agent,owner]){
   const page=await browser.newPage()
   page.setDefaultTimeout(7000)
   page.on('pageerror',e=>console.error(e.message))
   await page.goto(url)
   await page.getByLabel("User token").fill(token)
   await page.getByRole("button",{name:"Sign in"}).click()
   await page.getByText("Network outage",{exact:true}).first().click()
   await page.locator("article").first().waitFor()
   if(token===agent){
     await page.getByText("staff only").waitFor()
     await page.getByRole("button",{name:"Internal Note"}).click()
     await page.getByLabel("Message",{exact:true}).fill("Private diagnostic")
     await page.getByRole("button",{name:"Add note"}).click()
     await page.getByText("Private diagnostic",{exact:true}).waitFor()
   }else{
     await page.getByLabel("Message",{exact:true}).fill("Please follow up")
     await page.getByRole("button",{name:"Send",exact:true}).click()
     await page.getByText("Please follow up",{exact:true}).waitFor()
     assert.equal(await page.locator(".note").count(),0)
     assert.equal(await page.getByText("Private diagnostic").count(),0)
   }
   await page.getByRole("button",{name:"Profile"}).click()
   await page.getByRole("button",{name:"Sign out"}).click()
   await page.getByLabel("User token").waitFor()
   await page.close()
 }
}finally{await browser.close()}
