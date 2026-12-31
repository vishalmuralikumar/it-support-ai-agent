import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'

const browser = await chromium.launch({channel:process.env.BROWSER_CHANNEL || 'msedge'})
try {
  for (const width of [1280,375]) {
    const page = await browser.newPage({viewport:{width,height:800}})
    page.setDefaultTimeout(5000)
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    const tickets = [
      {ticket_id:'INC-1001', summary:'Finance app access request', status:'In progress', owner:'Service Desk'},
      {ticket_id:'INC-1002', summary:'Laptop VPN connectivity', status:'Waiting for user', owner:'Workplace Support'}
    ]
    let sent, feedback
    await page.route('**/*', route=>{
      const path = new URL(route.request().url()).pathname
      if (['/','/assistant.js','/assistant.css'].includes(path))
        return route.fulfill({path:fileURLToPath(new URL('../src/ai_agent/static'+(path==='/'?'/assistant.html':path),import.meta.url))})
      if(path==='/tickets') return route.fulfill({json:tickets})
      if(path==='/chat'){
        sent = route.request().postDataJSON()
        if(sent.message==='Pause') return route.fulfill({json:{conversation_id:'sample',approval_required:{action:'wipe_device',trace_id:'paused'}}})
        return route.fulfill({json:{conversation_id:'sample',reply:'Assigned to Workplace Support',trace_id:'trace'}})
      }
      if(path==='/feedback'){
        feedback=route.request().postDataJSON()
        return route.fulfill({json:{}})
      }
      if(path==='/conversations/sample/approval') return route.fulfill({json:{reply:'Approval declined'}})
      if(path==='/conversations/sample') return route.fulfill({json:{messages:[{role:'assistant',content:'Saved reply'}]}})
      if(path==='/conversations') return route.fulfill({json:[]})
      return route.abort()
    })
    await page.goto('http://localhost/')
    await page.locator('#token').fill('dummy')
    await page.getByText('Sign in',{exact:true}).click()
    await page.getByText('INC-1002').first().waitFor()
    await page.getByRole('searchbox').fill('VPN')
    assert.equal(await page.locator('.list button').count(),1)
    await page.locator('.list button').click()
    await page.getByRole('textbox').fill('Who owns this?')
    await page.getByText('Send',{exact:true}).click()
    await page.getByText('Assigned to Workplace Support').waitFor()
    assert.deepEqual(sent,{ticket_id:'INC-1002',message:'Who owns this?'})
    await page.getByText('Helpful',{exact:true}).click()
    await page.getByText('Feedback saved').waitFor()
    assert.deepEqual(feedback,{trace_id:'trace',thumbs:'up'})
    await page.getByRole('textbox').fill('Pause')
    await page.getByText('Send',{exact:true}).click()
    await page.getByText('Decline',{exact:true}).click()
    await page.getByText('Approval declined').waitFor()
    assert.equal(await page.locator('body').evaluate(el=>el.scrollWidth),width)
    await page.locator('nav button').first().click()
    await page.getByRole('searchbox').fill('')
    await page.getByRole('combobox').selectOption({label:'In progress'})
    await page.locator('.list button').click()
    await page.locator('h1').filter({hasText:'Finance'}).waitFor()
    await page.locator('nav button').first().click()
    await page.getByRole('combobox').selectOption('')
    await page.locator('.list button').last().click()
    await page.getByText('Saved reply').waitFor()
    await page.getByRole('button',{name:'Sign out'}).click()
    await page.locator('#token').waitFor()
    assert.deepEqual(errors,[])
    console.log(width,'passed')
    await page.close()
  }
} finally { await browser.close() }
