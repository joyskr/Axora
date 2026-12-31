// Browser-independent source/logic checks; not a browser or accessibility test.
const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm");
const path = require("node:path");
const src = fs.readFileSync(path.join(__dirname, "../prototype/app.js"),"utf8");
const elements=new Map(); let blob, clicked=false;
const getEl = selector => {if(!elements.has(selector))elements.set(selector,{dataset:{},classList:{toggle(){}},addEventListener(){},setAttribute(){},removeAttribute(){},showModal(){this.open=true},close(){this.open=false},click(){clicked=true},remove(){},querySelectorAll(){return[]},querySelector(){return null}});return elements.get(selector)};
const ctx=vm.createContext({console,Intl,Date,Math,Blob,setTimeout(){return 1},clearTimeout(){},matchMedia(){return{matches:false,addEventListener(){}}},localStorage:{getItem(){return null},setItem(){}},location:{hash:"#/billing"},window:{addEventListener(){},scrollTo(){}},document:{querySelector:getEl,querySelectorAll(){return[]},documentElement:{dataset:{}},addEventListener(){},createElement:getEl,body:{append(){}}},URL:{createObjectURL(b){blob=b;return "blob:demo"},revokeObjectURL(){}}});
vm.runInContext(src,ctx);
const ev=s=>vm.runInContext(s,ctx);
for(const [tab,expected] of Object.entries({overview:"Next renewal",subscription:"Paid subscription management",credits:"Credit allocations & expiry",usage:"Failed-job restoration",payments:"Payment and invoice history"})){
 const markup=ev('billingTab='+JSON.stringify(tab)+';billingPage()'); assert(markup.includes(expected),tab);
}
assert(ev('billingTab="credits";billingPage()').includes("Restored subscription"));
assert(ev('billingTab="subscription";billingPage()').includes("initially 7 days"));
assert(ev('mediaPage()').includes("Bundled sample · no live expiry"));
assert(ev('mediaPage()').includes("Free promotional outputs: 24 hours"));
assert(ev('settingsTab="storage";settingsPage()').includes("initially expire after 7 days"));
assert(ev('publicContent("help")').includes("Eligible paid-credit output on a Free account"));
for(const funding of ["promotional","paid"]){
 ev('studio.media="image";studio.operation="text";studio.funding='+JSON.stringify(funding)+';generate();endJob("COMPLETED")');
 const result=ev('JSON.stringify(assets[0])'); const a=JSON.parse(result);
 assert.equal(a.funding,funding);assert(a.expiry-Date.now()>(funding==="promotional"?23:167)*3600000);
 assert(ev('mediaCard(assets[0])').includes("Expires"));
 ev('assetDetail(assets[0].id)');assert(getEl("#dialog-content").innerHTML.includes(funding==="promotional"?"24 hours":"initially 7 days"));
}
ev('studio.media="video";studio.videoMode="preview";studio.operation="text";studio.funding="paid";generateVideo();endJob("COMPLETED")');
assert(ev('assets[0].video.resolution')==="480p");assert(ev('assets[0].funding')==="paid");
ev('downloadDemoInvoice("DEMO-ORDER-01")');
assert(clicked && blob.type==="application/pdf");
(async()=>{const data=Buffer.from(await blob.arrayBuffer());assert(data.toString().includes("NOT AN ISSUED INVOICE"));assert(data.toString().includes("Not charged"));if(process.env.SAMPLE_PDF_PATH)fs.writeFileSync(process.env.SAMPLE_PDF_PATH,data);console.log("PASS modular billing renders, expiry/funding mock state, image/video completions, sample PDF generation (no browser)");})().catch(err=>{console.error(err);process.exitCode=1});
