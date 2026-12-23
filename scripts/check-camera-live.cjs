// Author: Oleg Kholupov
// Copyright: Oleg Kholupov
// Trademark: Oleg Kholupov
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const base = "http://192.168.37.21";
async function check(){
    const browser = await chromium.launch({channel:"chrome",headless:true});
    try {
        const page = await browser.newPage({viewport:{width:1600,height:1100}});
        await page.goto(base,{waitUntil:"domcontentloaded"});
        const canvas = page.locator("canvas.webcamImage").first();
        await canvas.waitFor({timeout:15000});
        await page.waitForFunction(()=>document.querySelector("canvas.webcamImage")?.width===1280,null,{timeout:10000});
        await page.waitForTimeout(1500);
        const sample = ()=>canvas.evaluate(el=>{
            const test = document.createElement("canvas");
            test.width=160; test.height=90;
            const ctx=test.getContext("2d");
            ctx.drawImage(el,0,0,160,90);
            return Array.from(ctx.getImageData(0,0,160,90).data);
        });
        const first=await sample();
        await page.waitForTimeout(1800);
        const second=await sample();
        assert.ok(first.some((v,i)=>i%4!==3 && v>0));
        assert.ok(first.some((v,i)=>v!==second[i]));
        console.log("Mainsail visible canvas: two different frames");
        const state = (await (await fetch(base+"/webcam/state")).json()).result;
        console.log(state.source, "clients",state.stream.clients,"fps",state.stream.queued_fps);
        assert.ok(state.source.online && state.stream.clients>0);
    } finally {await browser.close();}
}
check().catch(err=>{console.error(err.message);process.exitCode=1;});

