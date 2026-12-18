"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if(text) node.textContent=text;
    if(cls) node.className=cls;
    return node;
  };
  const clean = v => v.toLowerCase().replaceAll("ё","е").replace(/[^\p{L}\d]+/gu," ").trim();
  const day = new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Yekaterinburg"}).format(new Date());
  const fmt = s => s.split("-").reverse().join(".");
  const size = n => n<1048576 ? Math.ceil(n/1024)+" КБ" : (n/1048576).toFixed(1)+" МБ";
  const controls = ["query","source","dept","group","period","sort"];
  const reader = $("reader");
  const params = new URLSearchParams(location.search);
  let rows=[], kind="", limit=12;
  function link(label,url) {
    const a=el("a",label+" ↗");
    a.href=url;
    a.rel="noopener noreferrer";
    a.target="_blank";
    return a;
  }
  const weekdays=["","Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье"];
  const parity={odd:" · нечётная неделя",even:" · чётная неделя"};
  function describe(e){
    const when=e.date?fmt(e.date):weekdays[e.weekday]+(parity[e.parity]||"");
    const range=e.date?"":"С "+fmt(e.from)+" по "+fmt(e.until);
    return [e.teacher,[when,e.time,e.place].join(" · "),e.subject,e.groups,range,
      ((e.date||e.until)<day?"Архив · ":"")+"Стр. "+e.page].filter(Boolean);
  }
  function openDoc(d,number=1) {
    $("reader-title").textContent=d.title;
    $("original").replaceChildren();
    for(const src of d.sources)$("original").append(link(src.label,src.url));
    $("alert").hidden=!d.warning;
    $("alert").textContent=d.warning;
    $("download").href=d.sources[0].url;
    $("download").removeAttribute("download");
    $("download").target="_blank";
    $("download").rel="noopener noreferrer";
    $("download").textContent="Оригинал "+d.ext.toUpperCase()+" ↗";
    const paper=$("paper"), save=$("extract");
    paper.replaceChildren();
    const term=clean($("query").value);
    const score=e=>(term&&clean(describe(e).join(" ")).includes(term)?0:4)+(e.page===Number(number)?0:2)+((e.date||e.until)<day?1:0);
    const events=[...(d.events||[])].sort((a,b)=>score(a)-score(b));
    save.hidden=paper.hidden=!events.length;
    if(events.length){
      const entries=events.map(describe);
      for(const lines of entries){
        const row=el("section");
        lines.forEach((v,i)=>row.append(el(i===0?"strong":i===lines.length-1?"small":"div",v)));
        paper.append(row);
      }
      const content=["Кафедра Онлайн. Выписка из расписания",d.title,d.sources[0].url,"Сверяйте время с оригиналом.",...entries.map(lines=>lines.join("\r\n"))].join("\r\n\r\n");
      save.href=URL.createObjectURL(new Blob(["\uFEFF",content],{type:"text/plain;charset=utf-8"}));
      save.download="Выписка "+d.title+".txt";
    }
    $("notice").textContent=(events.length?"Выписка по карточкам преподавателей. Сверяйте даты с оригиналом. ":"")+
      (d.sources[0].group?"Документ размещён во ВКонтакте.":"Для просмотра оригинала войдите в курс ИМЦТ в ЭдуКоне.");
    reader.showModal();
    paper.scrollTop=0;
  }
  $("close").onclick=()=>reader.close();
  reader.onclose=()=>{
    const save=$("extract");
    if(save.hasAttribute("href"))URL.revokeObjectURL(save.href);
    save.removeAttribute("href");
    if(params.has("ref")){params.delete("ref");render()}
  };
  function file(d,terms) {
    const card=el("article",null,"doc-row"), open=el("button",null,"open"), label=el("span");
    open.onclick=()=>openDoc(d);
    label.append(el("strong",d.title));
    const meta=[d.kind,d.department,d.sources.map(s=>s.label).join(", "),size(d.size)];
    label.append(el("span",meta.filter(Boolean).join(" · "),"row-meta"));
    if(d.groups.length)label.append(el("span",d.groups.join(", "),"row-meta"));
    const extra=(d.mentions||[]).filter(g=>g===$("group").value||terms.includes(clean(g)));
    if(extra.length)label.append(el("span","В тексте · "+extra.join(", "),"row-meta"));
    if(d.until){
      const prefix=d.period==="past"?"Прошло · ":d.until===day?"Сегодня · ":"";
      label.append(el("span",prefix+(d.kind==="Графики"?"До ":"")+fmt(d.until),"row-meta "+(d.period==="active"?"live":"")));
    }else if(d.hint)label.append(el("span","В тексте встречается "+fmt(d.hint)+" · сверьте дату","row-meta"));
    if(d.warning)label.append(el("span",d.warning,"row-meta warning"));
    if(d.events?.length){
      const hit=terms.length&&d.events.find(e=>terms.every(t=>clean(describe(e).join(" ")).includes(t)));
      const preview=hit?describe(hit).slice(0,2).join(" · "):"Посмотреть выписку";
      label.append(el("span",preview,"row-meta live"));
    }
    open.append(el("span",d.ext.toUpperCase(),"file-icon "+(d.ext==="pdf"?"":"other")),label);
    const save=el("a");
    save.href=d.ref?"?ref="+d.ref:d.sources[0].url;
    if(d.ref)save.onclick=e=>{if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey){e.preventDefault();openDoc(d)}};
    else {save.target="_blank";save.rel="noopener noreferrer"}
    save.setAttribute("aria-label","Открыть "+d.title);
    save.append(el("span","Открыть"),d.ref?" ›":" ↗");
    card.append(open,save);
    return card;
  }
  function render() {
    const query=clean($("query").value);
    const terms=query.match(/[а-я]{2,12} \d{2}(?: \d{1,2})?(?= |$)|[^ ]+/gu)||[];
    const matchTerm=(d,w)=>{
      if(!w.includes(" "))return d.search.includes(w);
      if(d.allGroups.length && /^[а-я]+ \d{2} \d{1,2}$/u.test(w))
        return d.allGroups.some(g=>clean(g)===w);
      return (" "+d.search+" ").includes(" "+w+" ");
    };
    const source=$("source").value;
    const matches=rows.filter(d=>
      (!source||d.sources.some(s=>source==="vk"?s.group&&s.group!=="archive":source==="edu"?!s.group:s.group===source)) &&
      (!$("dept").value||d.depts.includes($("dept").value)) &&
      (!$("group").value||d.allGroups.includes($("group").value)) &&
      (!$("period").value||d.period===$("period").value) &&
      terms.every(w=>matchTerm(d,w)));
    for(const btn of $("kinds").children){
      btn.setAttribute("aria-pressed",btn.value===kind);
      btn.lastChild.textContent=matches.filter(d=>!btn.value||d.kind===btn.value).length;
    }
    const result=matches.filter(d=>!kind||d.kind===kind);
    const order=$("sort").value;
    const rank=d=>(query&&d.head.includes(query)?-10:0)+
      (d.period==="active"?0:d.sources[0].group==="archive"?5:d.period==="past"?4:
       d.kind==="Комиссии"?3:d.kind==="Графики"?1:2);
    result.sort((a,b)=>{
      const alpha=a.title.localeCompare(b.title,"ru");
      if(order==="size")return b.size-a.size;
      if(order==="title")return alpha;
      if(order==="date")return b.until.localeCompare(a.until)||alpha;
      return rank(a)-rank(b)||(a.period==="active"?a.until.localeCompare(b.until):b.until.localeCompare(a.until))||alpha;
    });
    $("found").textContent="Найдено "+result.length+" из "+rows.length;
    $("sort-note").textContent=order==="smart"?"Сначала точные совпадения и ближайшие даты. Поиск по фамилии работает в выписках.":
      "Поиск по названию и группе. Даты указаны по Тюмени.";
    $("files").replaceChildren(...result.slice(0,limit).map(d=>file(d,terms)));
    if(!result.length)$("files").append(el("p","Ничего не найдено. Попробуйте часть фамилии или сбросьте фильтры.","empty-state"));
    $("more").hidden=result.length<=limit;
    const url=new URLSearchParams();
    for(const id of controls)if($(id).selectedIndex!==0&&$(id).value)url.set(id,$(id).value);
    if(kind)url.set("kind",kind);
    if(!params.has("ref"))history.replaceState(null,"",location.pathname+(url.size?"?"+url:""));
  }
  function change(){limit=12;render()}
  function reset(){
    controls.forEach(id=>id==="query"?$(id).value="":$(id).selectedIndex=0);
    kind="";
    change();
  }
  function init(data){
    rows=data.items;
    for(const d of rows){
      d.allGroups=[...d.groups,...(d.mentions||[])];
      d.depts=d.department.split(", ").filter(Boolean);
      d.head=clean([d.title,d.kind,d.department,d.until?fmt(d.until):"",...d.groups,...d.sources.map(s=>s.label)].join(" "));
      d.search=d.head+" "+clean((d.events||[]).flatMap(describe).join(" "));
      d.period=!d.until?"none":d.until<day?"past":"active";
    }
    $("summary").textContent= "Документов "+rows.length+" · Подборка от "+fmt(data.updated.slice(0,10));
    for(const k of ["",...new Set(rows.map(d=>d.kind).sort((a,b)=>a.localeCompare(b,"ru")))]){
      const btn=el("button",k||"Все документы");
      btn.value=k;
      btn.append(el("span"));
      btn.onclick=()=>{kind=k;change()};
      $("kinds").append(btn);
    }
    for(const [id,key] of [["dept","depts"],["group","allGroups"]]){
      for(const value of [...new Set(rows.flatMap(d=>d[key]))].sort((a,b)=>a.localeCompare(b,"ru"))){
        $(id).add(new Option(value,value));
      }
    }
    $("sources").append(link("ЭдуКон · ИМЦТ","https://educon2.tyuiu.ru/course/view.php?id=24502"));
    for(const [slug,name] of Object.entries(data.vk)){
      $("sources").append(link("ВК · "+name,"https://vk.ru/"+slug));
      if(rows.some(d=>d.sources.some(s=>s.group===slug)))$("source").add(new Option("ВК · "+name,slug));
    }
    for(const id of controls){
      if(params.has(id))$(id).value=params.get(id);
      if($(id).selectedIndex===-1)$(id).selectedIndex=0;
      $(id).oninput=change;
    }
    kind=rows.find(d=>d.kind===params.get("kind"))?.kind||"";
    $("reset").onclick=reset;
    document.querySelectorAll(".suggestions button").forEach(btn=>btn.onclick=()=>{
      reset();$("query").value=btn.textContent==="Стипендия"?"стипенди":btn.textContent;change();
    });
    $("more").onclick=()=>{limit+=12;render()};
    render();
    if(params.has("ref")){
      const doc=rows.find(d=>d.ref===params.get("ref"));
      if(doc)openDoc(doc,params.get("p"));
      else $("sort-note").textContent="Документ из карточки пока отсутствует в каталоге.";
    }
  }
  fetch("index.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(init).catch(()=>{
    $("summary").textContent="Каталог недоступен";
    $("files").textContent="Обновите страницу, чтобы повторить загрузку.";
  });
})();
