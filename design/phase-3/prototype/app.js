"use strict";
const $=s=>document.querySelector(s);
const $$=s=>[...document.querySelectorAll(s)];
const system=matchMedia("(prefers-color-scheme: dark)");
let preference="dark";
try{const saved=localStorage.getItem("axora-design-theme");if(["dark","light","system"].includes(saved))preference=saved;}catch{}
function setTheme(choice,persist=true){
  preference=choice;
  document.documentElement.dataset.theme=choice==="system"?(system.matches?"dark":"light"):choice;
  $$("[data-theme-choice]").forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset.themeChoice===choice)));
  if(persist)try{localStorage.setItem("axora-design-theme",choice);}catch{}
}
setTheme(preference,false);
system.addEventListener("change",()=>{if(preference==="system")setTheme("system",false);});
$$("[data-theme-choice]").forEach(btn=>btn.addEventListener("click",()=>setTheme(btn.dataset.themeChoice)));
const views=["studio","landing","admin","foundation"];
function showView(view){
  if(!views.includes(view))view="studio";
  views.forEach(v=>$("#view-"+v).hidden=v!==view);
  $$("[data-view]").forEach(btn=>{if(btn.dataset.view===view)btn.setAttribute("aria-current","page");else btn.removeAttribute("aria-current");});
}
function go(view){location.hash=view;showView(view);}
$$("[data-view]").forEach(btn=>btn.addEventListener("click",()=>go(btn.dataset.view)));
$$("[data-goto]").forEach(btn=>btn.addEventListener("click",()=>go(btn.dataset.goto)));
window.addEventListener("hashchange",()=>showView(location.hash.slice(1)));
showView(location.hash.slice(1));
const preset="A cinematic blue-hour landscape, luminous structures rising above a still sea, soft reflections, atmospheric light.";
let mode="simple", media="image", ratio="16:9";
const pressed=(selector,key,value)=>$$(selector).forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset[key]===value)));
function setMode(value){mode=value;pressed("[data-mode]","mode",value);$("#advanced-controls").hidden=value!=="advanced";}
function updateCanvas(){pressed("[data-ratio]","ratio",ratio);pressed("[data-media]","media",media);$("#canvas").style.setProperty("--ratio",ratio.replace(":","/"));$("#aspect-text").textContent=(media==="image"?"Image":"Video")+" · "+ratio;$("#duration-field").hidden=media!=="video";}
$$("[data-mode]").forEach(btn=>btn.addEventListener("click",()=>setMode(btn.dataset.mode)));
$$("[data-media]").forEach(btn=>btn.addEventListener("click",()=>{media=btn.dataset.media;updateCanvas();}));
$$("[data-ratio]").forEach(btn=>btn.addEventListener("click",()=>{ratio=btn.dataset.ratio;updateCanvas();}));
function count(){$("#prompt-count").textContent=$("#prompt").value.length+" / 600";$("#simulate").disabled=running||!$("#prompt").value.trim();}
$("#prompt").addEventListener("input",count);
$("#use-preset").addEventListener("click",()=>{$("#prompt").value=preset;count();$("#prompt").focus();});
let timer=null,running=false;
function setStatus(text,active=false){$("#status").textContent=text;$("#status").classList.toggle("active",active);}
function finish(status,message){clearTimeout(timer);timer=null;running=false;$("#cancel").hidden=true;$("#progress-wrap").hidden=true;setStatus(status);$("#demo-description").textContent=message;count();}
function resetDemo(){clearTimeout(timer);timer=null;running=false;$("#prompt").value=preset;$("#negative").value="";$("#seed").value="";$("#resolution").selectedIndex=0;$("#duration").selectedIndex=0;media="image";ratio="16:9";setMode("simple");updateCanvas();$("#cancel").hidden=true;$("#progress-wrap").hidden=true;$("#progress").value=0;setStatus("Ready to preview");$("#demo-description").textContent="This canvas illustrates the atmospheric dark visual language. Real model output is not connected.";count();}
$("#simulate").addEventListener("click",()=>{
  if(running||!$("#prompt").value.trim())return;
  running=true;count();$("#cancel").hidden=false;$("#progress-wrap").hidden=false;
  $("#progress").value=5;$("#stage-label").textContent="Demo queue";
  setStatus("Queued · demo",true);$("#demo-description").textContent="Simulating a local UI transition. No request was sent.";
  const steps=[["In progress · demo","Demo execution",52],["Finalizing · demo","Demo finalization",90],["Demo completed","Local state complete",100]];
  let n=0;
  function advance(){if(!running)return;const [status,stage,progress]=steps[n++];setStatus(status,true);$("#stage-label").textContent=stage;$("#progress").value=progress;if(n===steps.length){timer=setTimeout(()=>finish("Demo complete","Interaction preview complete. No generated result, actual credits or real job."),500);return;}timer=setTimeout(advance,1000);}
  timer=setTimeout(advance,850);
});
$("#cancel").addEventListener("click",()=>finish("Cancelled · demo","Local simulation cancelled. No generation or credit transaction occurred."));
$("#reset").addEventListener("click",resetDemo);
$("#job-filter").addEventListener("change",e=>$$("tbody tr[data-state]").forEach(row=>row.hidden=e.target.value!=="all"&&row.dataset.state!==e.target.value));
$("#action-demo").addEventListener("click",()=>$("#component-status").textContent="Primary action selected.");
$("#secondary-demo").addEventListener("click",()=>$("#component-status").textContent="Secondary action selected.");
resetDemo();
