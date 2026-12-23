// Author: Oleg Kholupov
// Copyright: Oleg Kholupov
// Trademark: Oleg Kholupov
// Read-only hardware checks. Only preview and cancel a mesh selection.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = "http://192.168.37.21";
async function query(path) {
    const r = await fetch(base + path);
    assert.ok(r.ok, String(r.status));
    return (await r.json()).result;
}
async function status() {
    const s = (await query("/printer/objects/query?webhooks=state&print_stats=state&extruder=target,temperature&heater_bed=target,temperature&toolhead=homed_axes&virtual_sdcard=file_path,is_active&configfile=save_config_pending&bed_mesh=profile_name&gcode_macro%20MESH_SELECT=ticket,choice")).status;
    assert.equal(s.webhooks.state,"ready");
    assert.equal(s.print_stats.state,"standby");
    assert.equal(s.virtual_sdcard.file_path,null);
    assert.equal(s.virtual_sdcard.is_active,false);
    assert.equal(s.toolhead.homed_axes,"");
    assert.equal(s.extruder.target,0);
    assert.equal(s.heater_bed.target,0);
    assert.equal(s.configfile.save_config_pending,false);
    assert.equal(s.bed_mesh.profile_name,"");
    const state = s["gcode_macro MESH_SELECT"];
    assert.deepEqual(state.ticket,[]);
    assert.equal(state.choice,"");
    console.log("ready standby XYZ unhomed, targets 0, queue and selection empty",s.extruder.temperature,s.heater_bed.temperature);
}
async function main() {
    await status();
    const browser = await chromium.launch({channel:"chrome", headless:true});
    try {
        const page = await browser.newPage({locale:"en-US",viewport:{width:1440,height:950}});
        page.setDefaultTimeout(5500);
        await page.addInitScript(()=>{
            window.WebSocket = class extends WebSocket {
                constructor(...args){
                    super(...args);
                    if (String(args[0]).includes("/websocket")) window.previewSocket = this;
                }

            };
        });
        const preview = data=>page.evaluate(data=>window.previewSocket.dispatchEvent(new MessageEvent("message",{data})),data);
        await page.goto(base,{waitUntil:"domcontentloaded",timeout:10000});
        await page.waitForFunction(()=>document.body.innerText.includes("DASHBOARD"),null,{timeout:14000});
        for (const cmd of ["MESH_DIALOG MATERIAL=ABS BED=100","MESH_SELECT JOB=s1_test.gcode MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=98,98,122,122 MESH=ASK"]) {
            await status();
            const r = await fetch(base+"/printer/gcode/script",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({script:cmd})});
            assert.equal(r.status,200);
            const dialog = page.locator(".v-dialog--active").filter({hasText:"ABS_100"});
            await dialog.waitFor();
            const buttons = await dialog.locator("button").allTextContents();
            console.log(cmd.split(" ")[0],buttons.map(x=>x.trim()));
            const preview = cmd.startsWith("MESH_DIALOG");
            const button = dialog.locator("button").filter({hasText:preview ? /^\s*Закрыть\s*$/i : /^\s*Отмена\s*$/i});
            await button.click();
            await dialog.waitFor({state:"hidden"});
            await page.waitForTimeout(350);
        }
        await status();
        await page.evaluate(()=>{
            const socket=window.previewSocket;
            const send=socket.send.bind(socket);
            socket.send=data=>{if(!String(data).includes("_S_ONE_CLICK")) send(data);};
        });
        const messages = JSON.parse(require("node:child_process").execFileSync("python",["-B",require("node:path").join(__dirname,"render-filament-preview.py")],{encoding:"utf8"}));

        // Deliver simulated Moonraker events only to this browser tab.
        for(const [index,batch] of messages.entries()){
            const title = index ? "Закончился филамент" : "Замена филамента";
            for(const line of batch){
                await preview(JSON.stringify({jsonrpc:"2.0",method:"notify_gcode_response",params:[line]}));
            }
            const window = page.locator(".v-dialog--active").filter({hasText:title});
            await window.waitFor();
            const labels = (await window.locator("button").allTextContents()).map(x=>x.trim());
            console.log("Simulated",title,labels);
            assert.ok(labels.includes("Выгрузить"));
            assert.equal(labels.includes("Загрузить"),index===0);
            await preview(JSON.stringify({jsonrpc:"2.0",method:"notify_gcode_response",params:["// action:prompt_end"]}));
            await window.waitFor({state:"hidden"});
        }
        await status();
    } finally { await browser.close(); }
}
main().catch(e=>{console.error(e.message.slice(0,350));process.exitCode=1;});

