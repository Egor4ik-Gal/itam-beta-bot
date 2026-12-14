"use strict";

const icons = {
  designatmisisnow: '<path d="m3 3 14 4 3 9-4 4-9-3L3 3Zm0 0 7 7M14 22l8-8"/><circle cx="12" cy="12" r="2"/>',
  hack_misis: '<path d="m7 6-6 6 6 6M17 6l6 6-6 6M14 4l-4 16"/>',
  robolabmisis: '<rect x="3" y="7" width="18" height="14" rx="4"/><path d="M12 7V3m-2 0h4M8 12v1m8-1v1m-6 4h4M1 12v4m22-4v4"/>',
  misisctf: '<path d="M5 22V3c5-4 9 5 15 0v11c-6 5-10-4-15 0"/>',
  aiknowledgeclub: '<circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="11" ry="4" transform="rotate(42 12 12)"/><ellipse cx="12" cy="12" rx="11" ry="4" transform="rotate(-42 12 12)"/>',
  home: '<path d="m3 10 9-7 9 7M5 9v11h14V9M10 20v-6h4v6"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
  user: '<circle cx="12" cy="7" r="4"/><path d="M4.5 21v-2a7.5 7.5 0 0 1 15 0v2"/>',
  users: '<circle cx="9" cy="7" r="4"/><path d="M2 21v-2a7 7 0 0 1 14 0v2M16 3.2a4 4 0 0 1 0 7.6m2 3a6 6 0 0 1 4 5.7V21"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  qr: '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="3" y="15" width="6" height="6" rx="1"/><rect x="15" y="3" width="6" height="6" rx="1"/><path d="M15 13v8h4m2-8v3h-3m3 5h.01"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  lock: '<rect x="4" y="10" width="16" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  book: '<path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1v15"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Zm0 2H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 1v6m-4 1h8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  send: '<path d="m3 10 18-7-7 18-3-8-8-3Zm8 3 10-10"/>'
};

function icon(name) {
  return '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

const navigation = [
  ["today", "Сегодня", "home"],
  ["events", "Афиша", "calendar"],
  ["opportunities", "Возможности", "compass"],
  ["profile", "Профиль", "user"]
];
const subnavigation = [
  ["opportunities", "Витрина", "compass"],
  ["mentors", "Менторы", "users"],
  ["people", "Люди", "search"]
];

const settings = () => state?.me?.settings || {navOrder:navigation.map(n=>n[0]),hidden:[],theme:"dark",font:"standard",accent:"#A398FF",wallpaper:"grid",banner:"default",medal:""};
const visibleNavigation = () => settings().navOrder.map(id=>navigation.find(n=>n[0]===id)).filter(n=>n&&!settings().hidden.includes(n[0]));
const visibleSubnavigation = () => subnavigation.filter(n=>!settings().hidden.includes(n[0]));
const allowedItem = i => !settings().hidden.includes(i.kind) && !(i.kind==="Ментор"&&settings().hidden.includes("mentors"));
function applySettings(){
  const s=settings();
  document.documentElement.dataset.theme=s.theme;
  document.documentElement.dataset.font=s.font||"standard";
  document.documentElement.dataset.wallpaper=s.wallpaper;
  document.documentElement.style.setProperty("--purple",s.accent);
  document.querySelector('meta[name="theme-color"]').content=s.theme==="light"?"#f6f6f8":"#101011";
  applyRewards();
}

const screen = document.querySelector("#screen");
const nav = document.querySelector("#navigation");
const subnav = document.querySelector("#subnavigation");
const checkIn = document.querySelector("#check-in");
const dialog = document.querySelector("#dialog");
const dialogTitle = document.querySelector("#dialog-title");
const dialogContent = document.querySelector("#dialog-content");
function links(items, active, className = "") {
  return items.map(([route, label, symbol]) =>
    '<a class="' + className + '" href="#' + route + '"' + (route === active ? ' aria-current="page"' : "") + '>' + icon(symbol) + "<span>" + label + "</span></a>"
  ).join("");
}

const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();
const headers = {"X-ITAM":"1","X-Telegram-Init-Data":tg?.initData || ""};
if(sessionStorage.getItem("demoRole")==="teacher")headers["X-Demo-Role"]="teacher";
const days = "Пн Вт Ср Чт Пт Сб Вс".split(" ");
let state, selected, category="Все", query="", timer, paused=matchMedia("(prefers-reduced-motion: reduce)").matches;
const esc = v => String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const fmt = s => new Date(s.slice(0,10)+"T12:00").toLocaleDateString("ru",{day:"numeric",month:"short"})+" "+s.slice(11,16);
const dateAt = (s,n) => new Date(Date.parse(s)+n*86400000).toISOString().slice(0,10);
const weekday = s => (new Date(s).getUTCDay()+6)%7;
const parity = s => Math.floor((Date.parse(s)-Date.parse("2026-08-31"))/604800000)%2 ? "нижняя":"верхняя";
const page = () => {
  const found=[...navigation,...subnavigation].find(([id])=>id===location.hash.slice(1))?.[0];
  return found&&!settings().hidden.includes(found)?found:visibleNavigation()[0]?.[0]||"today";
};
const btn = (action,label,cls="soft") => `<button class="${cls}" data-do="${action}">${label}</button>`;
const note = s => `<p class="hint">${s}</p>`;
const findItem = id => state.items.find(i=>i.id===Number(id));
const finished = i => Boolean(i.ends && i.ends < state.today);
const courseDates = i => fmt(i.start).trim()+(i.ends?" — "+fmt(i.ends).trim():"");
const courseLabel = i => (i.format||"Регулярный курс")+(i.club?" · "+findItem(i.club).title:"");
function modal(title,html){
  dialogTitle.textContent=title;
  dialogContent.innerHTML=html;
  photos(dialogContent);
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
function toast(message){
  const box=document.getElementById("toast");
  box.textContent=message;
  clearTimeout(timer);
  timer=setTimeout(()=>box.textContent="",3800);
}
async function api(path,body,binary=false){
  const r=await fetch("/api/"+path,{headers,method:body?"POST":"GET",body});
  if(!r.ok) throw Error((await r.json()).error);
  return binary?URL.createObjectURL(await r.blob()):r.json();
}
async function load(){
  try{
    state=await api("state");
    state.retryAt=Date.now()+state.me.refreshWait*1000;
    selected ||= state.today;
    if(settings().hidden.includes(category))category="Все";
    applySettings();
    render();
  }catch(e){screen.innerHTML=note(esc(e.message))+btn("reload","Повторить");}
}
function courseCover(i){
  const art=/c\+\+/i.test(i.title)?"cpp":"graph";
  return `<span class="course-cover ${art}">${i.photo?`<img data-photo="${i.id}" alt="">`:""}</span>`;
}
function card(i){
  return btn("view:"+i.id,`${i.kind==="Курс"?courseCover(i):""}<span><small>${i.kind} ${i.joined?"· Ты в списке":""} ${i.change?"· Изменения":""}</small>
    <strong>${esc(i.title)}</strong>${i.start?fmt(i.start)+" · ":""}${esc(i.place)}</span>${icon("chevron")}`,"tile");
}
const cards = items => items.map(card).join("")||note("Пока здесь пусто");
function mentor(i){
  return btn("view:"+i.id,`${i.photo?`<img data-photo="${i.id}" alt="">`:`<b>${esc(i.title[0])}</b>`}
  <strong>${esc(i.title)}</strong>${esc(i.place)}`,"portrait");
}
function photos(root){
  for(const img of root.querySelectorAll("[data-photo]")){
    if(img.loadingPhoto)continue;
    img.loadingPhoto=true;
    api("photo/"+img.dataset.photo,null,true).then(url=>{
      img.onload=()=>URL.revokeObjectURL(url);
      img.onerror=()=>{URL.revokeObjectURL(url);img.remove();};
      img.src=url;
    }).catch(()=>img.remove());
  }
}
const rewardCache=new Map();
const achievementId=value=>/^achievement:(\d+)$/.exec(value||"")?.[1];
async function rewardURL(id){
  if(!rewardCache.has(id))rewardCache.set(id,api("reward-image/"+id,null,true));
  return rewardCache.get(id);
}
async function applyRewards(){
  if(!state)return;
  const s=settings(),root=document.documentElement,medal=document.getElementById("achievement-medal");
  const owned=(type,value)=>state.rewards.includes(type+":"+value);
  const medalId=owned("medal",s.medal)?achievementId(s.medal):null;
  if(medal)medal.hidden=!medalId;
  root.style.removeProperty("--reward-wallpaper");
  root.style.removeProperty("--reward-banner");
  if(medal&&medalId){
    const achievement=state.achievements.find(a=>a.id===Number(medalId));
    medal.alt="Награда: "+(achievement?.title||"Победа на хакатоне");
    medal.src="/assets/victory-medal.svg";
    try{medal.src=await rewardURL(medalId);}catch{}
  }
  const wallpaperId=owned("wallpaper",s.wallpaper)?achievementId(s.wallpaper):null;
  if(wallpaperId){
    try{root.style.setProperty("--reward-wallpaper",`url("${await rewardURL(wallpaperId)}")`);}catch{}
  }
  const bannerId=owned("banner",s.banner)?achievementId(s.banner):null;
  if(bannerId){
    try{root.style.setProperty("--reward-banner",`url("${await rewardURL(bannerId)}")`);}catch{}
  }
}
function clubCover(i){
  const image=i.photo?`<img data-photo="${i.id}" alt="">`:icon(Object.hasOwn(icons,i.contact)?i.contact:"users");
  return `<span class="club-cover">${image}</span>`;
}
function clubCards(items){
  return '<div class="club-grid">'+items.map(i=>btn("view:"+i.id,clubCover(i)+`<strong>${esc(i.title)}</strong><small>${esc(i.place)}</small>`,"club-album")).join("")+'</div>';
}
function today(){
  const {today,me,items}=state;
  const monday=dateAt(selected,-weekday(selected));
  const week=parity(selected);
  const rows=[];
  function addLessons(lessons,item){
    for(const [w,d,a,b,title,place] of lessons){
      if((w===week||w==="обе")&&d===days[weekday(selected)])
        rows.push([a,title,place+" · до "+b,item]);
    }
  }
  addLessons(state.lessons);
  const mine=items.filter(i=>i.joined&&i.kind!=="Клуб"&&allowedItem(i));
  for(const i of mine){
    if(i.lessons.length){
      if(selected>=i.start.slice(0,10)&&(!i.ends||selected<=i.ends)) addLessons(i.lessons,i);
    }else if(i.start.startsWith(selected)) rows.push([i.start.slice(11),i.title,i.place,i]);
  }
  const deadlines=me.deadlines.filter(([s])=>s.slice(0,10)>=today);
  for(const [s,t] of deadlines)if(s.startsWith(selected))rows.push([s.slice(11),t,"Сдать · Moodle"]);
  const events=moodleEvents(me);
  for(const [s,t] of events) if(s.startsWith(selected)) rows.push([s.slice(11)||"День",t,"Moodle"]);
  const nextEvents=events.filter(([s])=>s.slice(0,10)>=today).slice(0,3);
  const mentors=items.filter(i=>i.kind==="Ментор"&&allowedItem(i));
  const future=[];
  for(const i of mine){
    if(!i.lessons.length){
      if(i.start.slice(0,10)>today)future.push(i);
      continue;
    }
    const from=[dateAt(today,1),i.start.slice(0,10)].sort().pop();
    for(let n=0;n<14;n++){
      const d=dateAt(from,n);
      if(i.ends&&d>i.ends)break;
      for(const [week,day,start,,title,place] of i.lessons){
        if((week==="обе"||week===parity(d))&&day===days[weekday(d)])
          future.push({...i,start:d+"T"+start,title:i.title===title?title:i.title+" · "+title,place});
      }
    }
  }
  const upcoming=future.sort((a,b)=>a.start.localeCompare(b.start))[0];
  const changes=mine.filter(i=>i.change&&!finished(i));
  const hasMedal=state.rewards.includes("medal:"+settings().medal);
  return `<div class="row today-heading${hasMedal?" has-reward":""}"><h1>${selected===today?"Сегодня":fmt(selected)}</h1><img id="achievement-medal" class="achievement-medal" alt="" hidden>${btn("schedule",esc(me.custom?"Моё расписание":me.grp||"Выбрать группу")+" ⌄")}</div>
  <div class="schedule-panel${hasMedal?" has-reward":""}">
  <div class="row week">${btn("prev","‹")}${btn("today",fmt(monday)+" — "+fmt(dateAt(monday,6))+" · "+week)}${btn("next","›")}</div>
  <div class="days">${days.map((d,n)=>{let s=dateAt(monday,n);return btn("date:"+s,d+"<strong>"+Number(s.slice(-2))+"</strong>",s===selected?"chosen":"")}).join("")}</div></div>
  <div class="agenda">${rows.sort(([a],[b])=>a.localeCompare(b)).map(([a,t,p,i])=>`<button ${i?'data-do="view:'+i.id+'"':"disabled"}><time>${a}</time><span><strong>${esc(t)}</strong>${esc(p)}${i?" · ITAM":""}</span></button>`).join("")||note(state.lessons.length?"На этот день занятий нет":"Выбери группу или загрузи своё расписание. Записи ITAM появятся здесь автоматически.")}</div>
  ${deadlines.length?"<h2>Дедлайны Moodle</h2>"+deadlines.slice(0,3).map(([s,t])=>btn("date:"+s.slice(0,10),esc(t)+" · "+fmt(s),"tile")).join(""):""}
  ${nextEvents.length?'<div class="row"><h2>Ближайшее в Moodle</h2>'+btn("calendar","Все →")+'</div>'+nextEvents.map(([s,t])=>btn("date:"+s.slice(0,10),esc(t)+" · "+fmt(s),"tile")).join(""):""}
  ${changes.length?"<h2>Что изменилось</h2>"+cards(changes):""}
  ${upcoming?"<h2>Дальше в планах</h2>"+card(upcoming):""}
  <div class="row"><h2>Новое в ITAM</h2><a href="#events">Афиша →</a></div>
  ${cards(items.filter(i=>i.start&&i.start.slice(0,10)>=today&&!i.joined).slice(0,2))}
  ${mentors.length?`<div class="row"><h2>Сделай первый шаг в IT с ментором</h2>${btn("pause",paused?"▶":"Ⅱ")}</div>
  <div class="wave">${mentors.map(mentor).join("")}</div>`:""}`;
}
let feed, section="news", tag="", following=false;
const clubs=()=>state.items.filter(i=>i.kind==="Клуб");
const clubFor=channel=>clubs().find(i=>i.contact===channel);
const sources=p=>p.sources||[{channel:"itatmisis",id:p.id}];
const sourceName=channel=>clubFor(channel)?.title||(channel==="itatmisis"?"ITAM":"@"+channel);
const sourceLine=p=>sources(p).map(s=>esc(sourceName(s.channel))).join(" · ");
const postKey=p=>(p.channel||"itatmisis")+"-"+p.id;
function postCards(posts){
  return posts.map(p=>btn("article:"+postKey(p),`${cover(p)}<span class="news-copy"><small>${fmt(p.date)} · ${sourceLine(p)}</small><strong>${esc(p.title)}</strong><span class="tags">${tags(p)}</span></span>`,"news-card card")).join("")||note("Публикаций пока нет");
}
async function loadFeed(){
  try{
    const response=await fetch("/news.json",{cache:"no-store"});
    if(!response.ok)throw Error();
    feed=await response.json();
  }catch{
    feed ||= {posts:[]};
  }
  const list=document.getElementById("list");
  if(list&&section==="news")list.innerHTML=results();
}
function cover(post){
  return post.photo?`<img class="cover" alt="" loading="lazy" src="/news-cover/${esc(post.channel||"itatmisis")}/${post.id}">`:"";
}
document.addEventListener("error",event=>{
  if(event.target.matches?.("img.cover"))event.target.hidden=true;
},true);
function tags(post){
  return post.tags.map(t=>`<span>#${esc(t)}</span>`).join("");
}
function article(key){
  const p=feed.posts.find(post=>postKey(post)===key);
  if(!p)return;
  const body=p.text.startsWith(p.title)?p.text.slice(p.title.length).trim():p.text;
  const originals=sources(p).map(s=>{
    const club=clubFor(s.channel);
    return (club?btn("view:"+club.id,"Клуб · "+esc(club.title)):"")+
      `<a class="primary" href="https://t.me/${esc(s.channel)}/${s.id}" target="_blank" rel="noopener noreferrer">Оригинал @${esc(s.channel)} ↗</a>`;
  }).join("");
  modal(p.title,cover(p)+note(sourceLine(p)+" · "+fmt(p.date))+
    `<div class="tags">${tags(p)}</div><p class="body">${esc(body)}</p>
     ${originals}`);
}
function results(){
  if(section==="news"){
    if(!feed)return note("Загружаем публикации…");
    if(!feed.posts.length)return note("Лента пока недоступна. События можно посмотреть во вкладке «Мероприятия».")+btn("feed","Повторить");
    const q=query.toLowerCase().trim();
    const pool=feed.posts.filter(p=>!following||sources(p).some(s=>clubFor(s.channel)?.joined));
    const posts=pool.filter(p=>(!tag||p.tags.includes(tag))&&[p.text,sourceLine(p),...p.tags].join(" ").toLowerCase().includes(q));
    const topics=[...new Set(pool.flatMap(p=>p.tags))];
    if(following&&!pool.length)return note("У твоих клубов пока нет новостей.")+btn("clubs","Найти клуб");
    return '<div class="filters">'+["",...topics].map(t=>btn("tag:"+esc(t),esc(t||"Все"),tag===t?"chosen":"soft")).join("")+'</div>'+
      note("Обновлено "+fmt(feed.updated)+" МСК")+postCards(posts);
  }
  const list=state.items.filter(i=>allowedItem(i)&&i.start&&(i.ends||i.start.slice(0,10))>=state.today&&
    (category==="Все"||category===i.kind)&&[i.title,i.body,i.place].join(" ").toLowerCase().includes(query.toLowerCase()));
  if(page()==="events") list.sort((a,b)=>a.start.localeCompare(b.start));
  return cards(list);
}
function catalog(){
  const news=section==="news";
  return `<h1>Афиша</h1><div class="feed-switch">
  ${btn("section:news","Новости",news&&!following?"chosen":"soft")}${btn("section:following","Подписки",news&&following?"chosen":"soft")}${btn("section:events","Мероприятия",news?"soft":"chosen")}</div>
  <input id="query" placeholder="Поиск по теме или названию" value="${esc(query)}">
  ${news?"":'<div class="filters">'+["Все","Курс","Хакатон","Встреча"].filter(k=>k==="Все"||!settings().hidden.includes(k)).map(k=>btn("filter:"+k,k,category===k?"chosen":"soft")).join("")+"</div>"}
  <div id="list">${results()}</div>`;
}
function intro(label, title, description) {
  return '<section class="intro"><p class="eyebrow">' + label + "</p><h1>" + title + '</h1><p class="description">' + description + "</p></section>";
}

function search(placeholder) {
  return '<label class="search">' + icon("search") + '<span class="sr-only">' + placeholder + '</span><input id="query" type="search" placeholder="' + placeholder + '" autocomplete="off"></label>';
}

function filters(names) {
  return '<div class="filters" aria-label="Фильтры">' + names.map(name =>
    '<button type="button" class="chip" data-filter="' + name + '" aria-pressed="' + (name === "Все") + '">' + name + "</button>"
  ).join("") + "</div>";
}

function action(title, note = "", symbol = "", className = "", command = "") {
  return '<button type="button" class="action card ' + className + '" ' + (command ? 'data-do="' + command + '"' : 'data-stub="' + title + '"') + '>' +
    (symbol ? icon(symbol) : "") + "<span><strong>" + title + "</strong>" +
    (note ? "<small>" + note + "</small>" : "") + "</span>" + icon("chevron") + "</button>";
}

function opportunitiesScreen() {
  return intro("Возможности ITAM", "Найдите своё в IT", "Клубы, курсы, проекты и люди, с которых можно начать") +
    search("Клуб, курс или справка") + filters(["Все", "Клубы", "Курсы", "Возможности"]) +
    '<div id="results"></div>';
}

function mentorsScreen() {
  return intro("ITAM Alumni", "Найдите своего ментора", "Выпускники помогают с карьерой, технологиями и выбором профессионального трека") +
    '<button type="button" class="action card callout" data-do="mentor-match"><span><small>Не знаете, кого выбрать?</small><strong>Опишите запрос — мы подберём</strong></span>' + icon("chevron") + "</button>" +
    search("Имя или направление") + filters(["Все", ...new Set(state.items.filter(i=>i.kind==="Ментор").map(i=>esc(i.place)))]) +
    '<p class="results-count" id="result-count" aria-live="polite"></p><div id="results"></div>';
}

function peopleScreen() {
  return intro("Сообщество ITAM", "Найдите своих", "Ищите одногруппников, участников клубов и людей с похожими интересами") +
    search("Имя, группа, клуб или интерес") +
    '<p class="privacy-note">' + icon("lock") + "Здесь видны только участники, которые сами открыли профиль</p>" +
    action("Подобрать по запросу", "Кого ищут и с чем готовы помочь", "search", "match") +
    '<h2 class="block-heading">Участники</h2><p class="section-note" id="result-count" aria-live="polite"></p><div id="results"></div>';
}

function clubShelf(){
  const joined=clubs().filter(i=>i.joined);
  if(!joined.length)return '<section class="enrolled">'+action("Мои клубы","Выбрать клубы и подписаться на новости","users","","clubs")+'</section>';
  return '<section class="enrolled"><h2>Мои клубы</h2><div class="course-list club-shelf">'+
    joined.map(i=>btn("view:"+i.id,clubCover(i)+`<strong>${esc(i.title)}</strong>`,"club-album")).join("")+
    btn("clubs",'<span class="club-cover">'+icon("plus")+'</span><strong>Найти клуб</strong>',"club-album")+'</div></section>';
}
function activityBoard(items){
  const tracked=items.filter(i=>["Курс","Хакатон","Встреча"].includes(i.kind));
  const byDay={};
  const totals={"Курс":0,"Хакатон":0,"Встреча":0};
  for(const item of tracked){
    totals[item.kind]+=item.visits.length;
    for(const day of item.visits)byDay[day]=(byDay[day]||0)+1;
  }
  const end=dateAt(state.today,6-weekday(state.today)),start=dateAt(end,-364);
  const cells=[],monthLabels=[];
  let previousMonth="";
  for(let week=0;week<53;week++){
    const day=dateAt(start,week*7),month=day.slice(0,7);
    monthLabels.push(month!==previousMonth?new Date(day+"T12:00").toLocaleDateString("ru",{month:"short"}):"");
    previousMonth=month;
  }
  for(let n=0;n<371;n++){
    const day=dateAt(start,n),count=byDay[day]||0,future=day>state.today;
    const dateLabel=new Date(day+"T12:00").toLocaleDateString("ru",{day:"numeric",month:"long"});
    const label=dateLabel+(future?": день ещё не наступил":": "+countLabel(count,["посещение","посещения","посещений"]));
    cells.push(`<span class="activity-day level-${future?0:Math.min(4,count)}${future?" is-future":""}" data-label="${label}" aria-label="${label}"></span>`);
  }
  const activeDays=Object.keys(byDay).filter(day=>day>=start&&day<=state.today).length;
  const total=Object.values(totals).reduce((a,b)=>a+b,0);
  return `<section class="activity-board card"><div class="activity-heading"><div><h2>Активность</h2><p>${countLabel(total,["посещение","посещения","посещений"])} · ${countLabel(activeDays,["активный день","активных дня","активных дней"])} за год</p></div>${icon("calendar")}</div>
    <div class="activity-stats">${[["Курс","Курсы"],["Хакатон","Хакатоны"],["Встреча","Мероприятия"]].map(([kind,label])=>`<span>${label}<strong>${totals[kind]}</strong></span>`).join("")}</div>
    <div class="activity-scroll" tabindex="0" aria-label="Карта посещений за последний год"><div class="activity-months" aria-hidden="true">${monthLabels.map(label=>`<span>${label}</span>`).join("")}</div><div class="activity-grid">${cells.join("")}</div></div>
    <div class="activity-legend"><span>Пн — Вс, последние 53 недели</span><span>Меньше ${[0,1,2,3,4].map(n=>`<i class="activity-day level-${n}"></i>`).join("")} Больше</span></div></section>`;
}
function profile() {
  const {me,items}=state;
  const courses=items.filter(i=>i.joined&&i.kind==="Курс");
  const enrolled=courses.length?'<section class="enrolled"><h2>Мои курсы</h2>'+courseList(courses)+'</section>':"";
  const extras=action("Мои записи","Ближайшие мероприятия и встречи","calendar","","bookings")+
    action("Расписание",esc(me.custom?"Личное расписание":me.grp||"Выбор группы и загрузка CSV"),"calendar","","schedule")+
    action("Календарь Moodle",me.feed?(me.feed.failed?"Ошибка синхронизации · проверить":"Обновлено "+fmt(me.feed.synced)+" МСК"):"Подключить автообновление дедлайнов","book","","calendar")+
    action("Персонализация","Порядок разделов, тема, цвет, обои и баннер","compass","","customize")+
    action("Сервисы","ITAM, МИСИС и Moodle","compass","","services")+
    (state.admin?action("Управление","Заявки, обращения, события и группы","users","","admin"):"");
  const rewardLabel=r=>{
    if(r==="badge:achievement")return "Достижение подтверждено";
    if(r==="badge:hackathon-winner")return "Победитель хакатона";
    if(r==="wallpaper:champion")return "Победное свечение";
    if(r==="banner:hackathon-gold")return "Золотой баннер";
    const match=/^(medal|wallpaper|banner):achievement:(\d+)$/.exec(r);
    if(match){const a=state.achievements.find(a=>a.id===Number(match[2]));return ({medal:"Медаль",wallpaper:"Обои",banner:"Баннер"}[match[1]])+" · "+(a?.title||"Хакатон");}
    return r;
  };
  const rewards=state.rewards.length?state.rewards.map(r=>'<span class="reward">'+esc(rewardLabel(r))+'</span>').join(""):note("Первые награды появятся после подтверждения достижения.");
  const bannerAchievement=state.achievements.find(a=>a.id===Number(achievementId(me.settings.banner)));
  const bannerText=findItem(bannerAchievement?.item)?.reward_text||"";
  return '<div class="profile-banner '+esc(me.settings.banner)+'"><div class="profile-header"><div class="avatar" aria-hidden="true">'+esc(me.name[0])+'</div><div><p class="eyebrow">'+(state.demo&&state.admin?'Преподаватель · демо':'Профиль участника')+'</p><h1>'+esc(me.name)+'</h1></div></div>'+
    (bannerText?'<p class="reward-caption">'+esc(bannerText)+'</p>':"")+'<div class="level"><strong>Уровень '+me.level+'</strong><span>'+me.xp+' XP</span></div></div>'+
    (state.demo?'<div class="buttons">'+btn('demo-role',state.admin?'Войти как студент':'Войти как преподаватель','secondary')+(state.admin?btn('launch','Запустить курс','primary'):'')+'</div>':'')+activityBoard(items)+
    '<section class="rewards"><h2>Награды и открытые материалы</h2><div class="reward-list">'+rewards+'</div></section>'+clubShelf()+enrolled+
    '<section class="feature card"><div class="feature-top"><span class="tile-icon">'+icon("trophy")+'</span><div><h2>Достижения и перезачёт</h2><p>Подай победу на хакатоне, результат для перезачёта или другое достижение. После проверки начисляются XP и открываются награды.</p></div></div>'+
    '<div class="buttons">'+btn("achievement",icon("plus")+"Подать достижение","primary")+btn("applications","Мои заявки","secondary")+'</div></section>'+
    '<div class="list">'+action("Посещения мероприятий","Мероприятия, на которых вы отметились","calendar","","visits")+
    action("Посещения курсов","Курсы и даты посещённых занятий","book","","courseVisits")+extras+
    '<label class="profile-option card"><span class="tile-icon">'+icon("users")+'</span><span><strong>Публичный профиль</strong><small>Показывать анкету в поиске участников. Настройка сохраняется на сервере.</small></span><input class="switch" type="checkbox" role="switch" aria-label="Публичный профиль" id="public-profile"'+(me.public?" checked":"")+'></label>'+
    action("Анкета профиля","О себе, интересы и плашки для знакомств","user","","questionnaire")+
    action("Оспорить посещение","Укажи событие, дату и причину — организатор проверит обращение","calendar","","dispute")+'</div>'+
    '<section class="feature card feedback"><div class="feature-top"><span class="tile-icon">'+icon("send")+'</span><div><h2>Помоги сделать бот лучше</h2><p>Сообщения об ошибках и идеи сохраняются и доступны организаторам.</p></div></div>'+
    '<form id="feedback" data-kind="idea"><div class="feedback-types"><button type="button" class="chip" data-feedback="idea" aria-pressed="true">Поделиться идеей</button><button type="button" class="chip" data-feedback="bug" aria-pressed="false">Сообщить об ошибке</button></div>'+
    '<label id="feedback-label" for="message">Что можно улучшить?</label><textarea id="message" maxlength="4000" placeholder="Расскажи об идее или впечатлении от бота"></textarea><output class="counter" for="message" id="counter">0 / 4000</output><button class="primary" type="submit" disabled>Отправить</button></form></section>';
}

function matches(query, ...fields) {
  return fields.some(field => field.toLocaleLowerCase("ru").includes(query));
}

function countLabel(number, forms) {
  const tens = number % 100;
  const ones = number % 10;
  if (tens >= 11 && tens <= 14) return number + " " + forms[2];
  if (ones === 1) return number + " " + forms[0];
  if (ones >= 2 && ones <= 4) return number + " " + forms[1];
  return number + " " + forms[2];
}


function courseList(items){
  return '<div class="course-list">'+items.map(i=>
    btn("view:"+i.id,courseCover(i)+'<span class="course-tag">'+icon("book")+' '+esc(courseLabel(i))+'</span><h3>'+esc(i.title)+'</h3><p class="section-note">'+courseDates(i)+' · '+esc(i.place)+(finished(i)?" · Завершён":i.joined?" · Вы записаны":"")+'</p>',"course")
  ).join("")+'</div>';
}
function renderResults(){
  const results=screen.querySelector("#results");
  if(!results)return;
  const current=page();
  const count=screen.querySelector("#result-count");
  const q=screen.querySelector("#query").value.toLocaleLowerCase("ru").trim();
  const empty='<p class="card placeholder">Ничего не найдено</p>';
  const list=items=>'<div class="list">'+items.map(i=>action(esc(i.title),esc(i.place),"","","view:"+i.id)).join("")+'</div>';
  if(current==="people"){
    const found=state.people.filter(i=>matches(q,i.name,i.grp||"",i.about,i.interests));
    count.textContent=countLabel(found.length,["участник","участника","участников"]);
    results.innerHTML=found.length?'<div class="list">'+found.map(i=>action(esc(i.name),esc([i.grp,i.interests].filter(Boolean).join(" · ")),"user","","person:"+i.id)).join("")+'</div>':empty;
    return;
  }
  const found=state.items.filter(i=>allowedItem(i)&&matches(q,i.title,i.body,i.place,i.kind));
  if(current==="mentors"){
    const mentors=found.filter(i=>i.kind==="Ментор"&&(category==="Все"||i.place===category));
    count.textContent=countLabel(mentors.length,["ментор","ментора","менторов"]);
    results.innerHTML=mentors.length?list(mentors):empty;
    return;
  }
  const courses=found.filter(i=>i.kind==="Курс"&&!finished(i)&&["Все","Курсы"].includes(category));
  const clubItems=found.filter(i=>i.kind==="Клуб"&&["Все","Клубы"].includes(category));
  const other=found.filter(i=>!["Курс","Ментор","Клуб"].includes(i.kind)&&["Все","Возможности"].includes(category));
  results.innerHTML=((courses.length?'<h2 class="block-heading">Курсы и интенсивы</h2><p class="section-note">Занятия выбранных курсов появятся в расписании</p>'+courseList(courses):"")+
    (clubItems.length?'<h2 class="block-heading">Клубы и проекты</h2>'+clubCards(clubItems):"")+
    (other.length?'<h2 class="block-heading">Мероприятия</h2>'+list(other):""))||empty;
  photos(results);
}
function visits(courses){
  const rows=state.items.filter(i=>(i.kind==="Курс")===courses)
    .flatMap(i=>i.visits.map(day=>[day,i.title])).sort(([a],[b])=>b.localeCompare(a));
  modal(courses?"Посещения курсов":"Посещения мероприятий",rows.map(([day,title])=>note("✓ "+fmt(day)+" · "+esc(title))).join("")||note("Пока нет отметок. Отсканируй QR на занятии."));
}
function openDialog(title, message) {
  dialogTitle.textContent = title;
  dialogContent.textContent = message;
  if (!dialog.open) dialog.showModal();
}

screen.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;

  if (button.dataset.filter) {
    category = button.dataset.filter;
    for (const chip of screen.querySelectorAll("[data-filter]")) {
      chip.setAttribute("aria-pressed", chip === button);
    }
    renderResults();
  } else if (button.dataset.stub) {
    openDialog(button.dataset.stub, "Эта функция пока не подключена.");
  } else if (button.dataset.feedback) {
    const isBug = button.dataset.feedback === "bug";
    screen.querySelector("#feedback").dataset.kind=button.dataset.feedback;
    screen.querySelector("#feedback-label").textContent = isBug ? "Что случилось?" : "Что можно улучшить?";
    screen.querySelector("#message").placeholder = isBug ? "Опиши ошибку и как она возникла" : "Расскажи об идее или впечатлении от бота";
    for (const option of screen.querySelectorAll("[data-feedback]")) {
      option.setAttribute("aria-pressed", option === button);
    }
  }
});

screen.addEventListener("input", event => {
  if (event.target.id === "query") renderResults();
  if (event.target.id === "message") {
    const message = event.target.value;
    screen.querySelector("#counter").value = message.length + " / 4000";
    screen.querySelector("#feedback [type=submit]").disabled = !message.trim();
  }
});

screen.addEventListener("change", async event => {
  if (event.target.id !== "public-profile") return;
  const body=new FormData();
  body.set("about",state.me.about);body.set("interests",state.me.interests);body.set("contact",state.me.contact||"");
  body.set("public",event.target.checked?"1":"0");
  try{await api("profile",body);state.me.public=event.target.checked;toast("Публичность профиля сохранена");}
  catch(e){event.target.checked=!event.target.checked;error(e);}
});

screen.addEventListener("submit", async event => {
  if (event.target.id !== "feedback") return;
  event.preventDefault();
  const form=event.target,button=form.querySelector("[type=submit]");
  const body=new FormData();body.set("kind",form.dataset.kind);body.set("message",form.querySelector("#message").value);
  button.disabled=true;
  try{await api("feedback",body);form.querySelector("#message").value="";form.querySelector("#counter").value="0 / 4000";toast("Спасибо! Сообщение сохранено");}
  catch(e){error(e);button.disabled=false;}
});


function render(){
  const current=page();
  const nested=subnavigation.some(([route])=>route===current);
  nav.innerHTML=links(visibleNavigation(),nested?"opportunities":current,"nav-link");
  nav.style.gridTemplateColumns=`repeat(${visibleNavigation().length},1fr)`;
  subnav.innerHTML=nested?'<div class="subnav-shell"><nav class="subnav" aria-label="Возможности">'+links(visibleSubnavigation(),current)+'</nav></div>':"";
  const views={today,events:catalog,opportunities:opportunitiesScreen,mentors:mentorsScreen,people:peopleScreen,profile};
  screen.className=current;
  screen.innerHTML=views[current]();
  photos(screen);
  if(current==="profile"){
    const activity=screen.querySelector(".activity-scroll");
    if(activity)activity.scrollLeft=activity.scrollWidth;
  }
  if(current==="events"&&section==="news")loadFeed();
  if(nested){
    screen.querySelector("#query").value=query;
    for(const chip of screen.querySelectorAll("[data-filter]")) chip.setAttribute("aria-pressed",chip.dataset.filter===category);
    renderResults();
  }
  const wave=screen.querySelector(".wave");
  if(wave){
    let hold=0, last=performance.now(), offset=0;
    if(wave.scrollWidth>wave.clientWidth){
      wave.innerHTML+=wave.innerHTML;
      for(const ev of ["pointerdown","wheel","focusin","touchmove"]) wave.addEventListener(ev,()=>hold=performance.now()+4500);
      function move(now){
        if(!wave.isConnected)return;
        if(!dialog.open&&!paused&&now>hold){
          offset+=Math.min(50,now-last)*.042;
          if(offset>=1){wave.scrollLeft+=Math.floor(offset);offset%=1;}
          if(wave.scrollLeft>=(wave.scrollWidth+12)/2)wave.scrollLeft-= (wave.scrollWidth+12)/2;
        }
        last=now;
        requestAnimationFrame(move);
      }
      requestAnimationFrame(move);
    }
    photos(wave);
    if(location.hash==="#today-mentors")wave.scrollIntoView({block:"center"});
  }
  applyRewards();
}


const input=(name,label,type="text",value="",extra="required")=>`<label>${label}<input type="${type}" name="${name}" value="${esc(value)}" ${extra}></label>`;
const upload=(accept,label="Файл")=>input("file",label,"file","",`required accept="${accept}"`);
const form=(path,contents,label)=>`<form data-api="${path}">${contents}<button class="primary">${label}</button></form>`;
const template='<a href="/schedule.csv" download>Скачать шаблон CSV ↓</a>'+note("UTF-8 · разделитель ; · верхняя неделя с 31 августа 2026, далее чередование. Время московское.");
function schedule(){
  modal("Расписание", (state.groups.length?form("schedule",'<select name="group">'+state.groups.map(n=>`<option ${state.me.grp===n?"selected":""}>${esc(n)}</option>`).join("")+'</select>',"Использовать группу"):note("Организатор пока не загрузил группы"))+
    "<h2>Личное расписание</h2>"+template+note("Новая загрузка заменит личное расписание. При возврате к группе оно удалится.")+form("schedule",upload(".csv"),"Загрузить своё"));
}
async function clubPage(i){
  const programs=state.items.filter(c=>c.club===i.id&&!finished(c));
  const adminTools=state.admin?'<h2>Управление</h2>'+btn("edit:"+i.id,"Изменить карточку")+note("Подписчики · "+i.taken)+i.people.map(p=>note(esc(p.name))).join(""):"";
  modal(i.title,`${i.photo?'<img class="hero" data-photo="'+i.id+'" alt="">':""}
    <p class="body">${esc(i.body)}</p>
    ${i.contact?'<a href="https://t.me/'+esc(i.contact)+'" target="_blank" rel="noopener noreferrer">@'+esc(i.contact)+' ↗</a>':""}
    ${btn("follow:"+i.id,i.joined?"Отписаться":"Подписаться",i.joined?"soft":"primary")}
    ${note("Подписка в ITAM.Bot добавляет новости клуба в «Афиша → Подписки».")}
    ${programs.length?"<h2>Курсы клуба</h2>"+courseList(programs):""}
    ${state.admin?btn("launch:"+i.id,"Запустить курс клуба"):""}
    ${adminTools}<h2>Новости клуба</h2><div id="club-news">${note("Загружаем новости…")}</div>`);
  const panel=dialogContent.querySelector("#club-news");
  if(!feed)await loadFeed();
  panel.innerHTML=postCards(feed.posts.filter(p=>sources(p).some(s=>s.channel===i.contact)));
}
function detail(i){
  if(i.kind==="Клуб")return clubPage(i);
  const mentor=i.kind==="Ментор";
  modal(i.title,`${i.kind==="Курс"?courseCover(i):i.photo?`<img class="hero" data-photo="${i.id}" alt="">`:""}
    <small>${i.kind==="Курс"?esc(courseLabel(i)):i.kind} · ${esc(i.place)}</small>${i.start?note(courseDates(i)+" МСК"):""}
    ${i.change?note(esc(i.change)):""}<p class="body">${esc(i.body)}</p>
    ${i.repeat==="daily"?note("Ежедневно · "+i.start.slice(11)+" — "+i.finish):i.lessons.map(row=>note(esc(row.join(" · ")))).join("")}
    ${i.contact?`<a class="primary" href="https://t.me/${esc(i.contact)}">Написать в Telegram ↗</a>`:""}
    ${mentor?"":finished(i)?note("Курс завершён. Запись закрыта."):note("Записались "+i.taken+" из "+i.capacity)+
      (i.joined?btn("cancel:"+i.id,"Отменить запись"):i.taken<i.capacity?btn("join:"+i.id,"Записаться","primary"):note("Места закончились"))}
    ${i.materials.length?"<h2>Материалы</h2>"+i.materials.map(f=>btn("file:"+f.id,esc(f.title)+" · "+fmt(f.opens)+" ↓")).join(""):""}<h2>Вопрос организатору</h2>${form("feedback",`<input type="hidden" name="kind" value="question"><input type="hidden" name="item" value="${i.id}"><label>Твой вопрос<textarea name="message" minlength="3" maxlength="2000" required placeholder="Спроси о курсе или встрече"></textarea></label><label class="anon-check"><input type="checkbox" name="anonymous" value="1" checked> Анонимно</label>`,"Отправить вопрос")}${state.admin?'<h2>Управление</h2>'+btn("edit:"+i.id,"Изменить карточку")+(mentor?"":btn("qr:"+i.id,"Открыть QR на 5 минут")+note("Участники и даты посещений")+i.people.map(p=>note(esc(p.name)+" · "+p.id+" · "+esc(p.days||"нет отметок"))).join("")+
    (i.kind==="Курс"?"<h2>Занятия курса</h2>"+template+form("schedule",`<input type="hidden" name="item" value="${i.id}">`+upload(".csv"),"Заменить расписание курса"):"")+
    "<h2>Лекция или ДЗ</h2>"+form("admin/material/"+i.id,input("title","Название")+input("opens","Открыть с (МСК)","datetime-local",state.today+"T00:00")+upload(".pdf,.pptx,.docx,.txt,.zip","Файл до 15 МБ"),"Добавить материал")):""}`);
}
function edit(i={}){
  modal(i.id?"Редактирование":"Новая карточка",form("admin/item",`
    <input type="hidden" name="id" value="${i.id||""}">
    <select name="kind">${(i.kind?[i.kind]:["Курс","Ментор","Встреча","Хакатон","Клуб"]).map(k=>"<option>"+k+"</option>").join("")}</select>
    ${input("title","Название или имя","text",i.title)}
    <label>Описание<textarea required name="body">${esc(i.body)}</textarea></label>
    ${input("place","Место или направление","text",i.place)}
    <fieldset>${input("start","Начало или старт курса (МСК)","datetime-local",i.start)}${input("capacity","Мест","number",i.capacity||30,'required min="1"')}</fieldset>
    <fieldset id="term">
      <label>Формат<select name="format"><option>Семестровый</option><option>Интенсив</option></select></label>
      <label>Клуб-организатор<select name="club"><option value="">Без клуба</option>${clubs().map(c=>`<option value="${c.id}">${esc(c.title)}</option>`).join("")}</select></label>
      ${input("ends","Последний день курса включительно","date",i.ends)}
      <label>Расписание<select name="repeat"><option value="weekly">Еженедельно в день старта</option><option value="daily">Каждый день</option>${i.repeat==="csv"||(!i.repeat&&i.lessons?.length)?'<option value="csv">Загруженный CSV</option>':""}</select></label>
      ${input("finish","Конец каждого занятия (МСК)","time",i.finish)}
      ${note("Для сложного расписания загрузи CSV в карточке после создания курса.")}
    </fieldset>
    ${input("contact","@username ментора или канала клуба","text",i.contact,"")}
    <fieldset id="reward-fields"><label>Что выдаётся победителю<select name="reward_type"><option value="medal">Медаль в расписании</option><option value="wallpaper">Обои приложения</option><option value="banner">Баннер профиля</option></select></label>${input("reward_text","Подпись награды победителя","text",i.reward_text,'maxlength="200"')}<p class="hint" id="reward-size"></p>${note("Выдаётся только выбранный тип награды. PNG с прозрачностью сохраняется.")}</fieldset>
    ${input("photo","Фото, обложка или изображение награды","file","",'accept="image/*"')}`,"Сохранить"));
  const select=dialogContent.querySelector("select"),fields=dialogContent.querySelector("fieldset");
  const term=dialogContent.querySelector("#term"),rewardFields=dialogContent.querySelector("#reward-fields");
  const f=select.form.elements;
  f.format.value=i.format|| (i.club?"Семестровый":"Интенсив");
  f.club.value=i.club||"";
  f.repeat.value=i.repeat||(i.lessons?.length?"csv":f.format.value==="Интенсив"?"daily":"weekly");
  f.reward_type.value=i.reward_type||"medal";
  const rewardSizes={medal:"Предпочтительно: 1:1, минимум 512 × 512 px. Лучше PNG с прозрачным фоном.",wallpaper:"Предпочтительно: 9:16, 1080 × 1920 px. Важные детали размещай по центру.",banner:"Предпочтительно: 5:1 (15:3), 1500 × 300 px. Текст и главный объект — по центру."};
  const syncRewardSize=()=>dialogContent.querySelector("#reward-size").textContent=rewardSizes[f.reward_type.value];
  f.reward_type.onchange=syncRewardSize;syncRewardSize();
  select.onchange=()=>{
    fields.hidden=fields.disabled=["Ментор","Клуб"].includes(select.value);
    term.hidden=term.disabled=select.value!=="Курс";
    rewardFields.hidden=rewardFields.disabled=select.value!=="Хакатон";
  };
  function syncTerm(){
    f.club.required=f.format.value==="Семестровый";
    f.ends.min=f.start.value.slice(0,10);
    f.finish.disabled=f.finish.parentElement.hidden=f.repeat.value==="csv";
  }
  f.format.onchange=()=>{
    if(f.repeat.value!=="csv")f.repeat.value=f.format.value==="Интенсив"?"daily":"weekly";
    syncTerm();
  };
  f.start.onchange=f.repeat.onchange=syncTerm;
  syncTerm();
  select.onchange();
}
const statusText=s=>({pending:"На проверке",approved:"Одобрено",rejected:"Отклонено"}[s]||s);
function achievementForm(){
  const hackathons=state.items.filter(i=>i.kind==="Хакатон");
  modal("Подать достижение",form("achievements",'<label>Тип заявки<select name="kind"><option value="hackathon_win">Победа на хакатоне</option><option value="transfer">Перезачёт предмета</option><option value="other">Другое достижение</option></select></label>'+
    '<label>Хакатон<select name="item"><option value="">Без привязки</option>'+hackathons.map(i=>'<option value="'+i.id+'">'+esc(i.title)+'</option>').join("")+'</select></label>'+
    input("title","Название результата")+'<label>Описание<textarea name="description" maxlength="2000" placeholder="Место, соревнование, предмет и другие детали"></textarea></label>'+
    note("Если выбрать хакатон, после одобрения откроется награда, назначенная его организатором.")+
    upload(".pdf,.png,.jpg,.jpeg,.zip","Подтверждение · PDF, изображение или ZIP до 5 МБ"),"Отправить на проверку"));
}
function applications(){
  modal("Мои заявки",state.achievements.filter(a=>a.student===state.me.id).map(a=>'<article class="application card"><strong>'+esc(a.title)+'</strong><p>'+esc(a.description)+'</p><small>'+statusText(a.status)+' · '+esc(a.filename)+'</small>'+btn("achievement-file:"+a.id,"Скачать файл")+'</article>').join("")||note("Заявок пока нет"));
}
function questionnaire(){
  modal("Анкета профиля",form("profile",'<input type="hidden" name="public" value="'+(state.me.public?"1":"0")+'">'+
    '<label>О себе<textarea name="about" maxlength="1000" required>'+esc(state.me.about)+'</textarea></label>'+
    '<label>Интересы через запятую<textarea name="interests" maxlength="500" required>'+esc(state.me.interests)+'</textarea></label>'+input("contact","@username в Telegram","text",state.me.contact,"")+note("Имя берётся из Telegram, группа — из настроек расписания."),"Сохранить анкету"));
}
function disputeForm(){
  modal("Оспорить посещение",form("disputes",'<label>Событие<select name="item">'+state.items.filter(i=>i.kind!=="Ментор"&&i.kind!=="Клуб").map(i=>'<option value="'+i.id+'">'+esc(i.title)+'</option>').join("")+'</select></label>'+
    input("day","Дата посещения","date",state.today)+'<label>Причина<textarea name="reason" minlength="5" maxlength="2000" required placeholder="Например: QR отсканирован, но отметка не появилась"></textarea></label>',"Отправить обращение")+
    '<h2>Мои обращения</h2>'+state.disputes.filter(d=>d.student===state.me.id).map(d=>note(esc(d.title)+" · "+esc(d.day)+" · "+statusText(d.status))).join(""));
}
async function mentorSearch(){
  const query=dialogContent.querySelector('[name="query"]').value;
  const result=await api("mentor-match",new URLSearchParams({query}));
  const box=dialogContent.querySelector("#mentor-results");
  box.innerHTML=result.matches.length?result.matches.map(i=>'<article class="application card"><strong>'+esc(i.title)+'</strong><p>'+esc(i.place)+'</p><small>'+esc(i.reason)+'</small>'+btn("view:"+i.id,"Открыть профиль")+'</article>').join(""):note("Точных совпадений нет. Попробуй указать технологию или направление: Python, UX, ML, SQL.");
}
function customize(){
  const s=settings();
  const moduleLabels={today:"Сегодня",events:"Афиша",opportunities:"Возможности",profile:"Профиль",mentors:"Менторы",people:"Люди","Курс":"Курсы","Хакатон":"Хакатоны","Встреча":"Встречи"};
  const rows=s.navOrder.map((id,n)=>'<div class="custom-row"><strong>'+moduleLabels[id]+'</strong><span>'+btn("move:"+id,"←")+btn("move-back:"+id,"→")+(id==="profile"?'<button class="soft" disabled title="Профиль нужен для доступа к настройкам">Закреплён</button>':btn("hide:"+id,s.hidden.includes(id)?"Показать":"Скрыть"))+'</span></div>').join("");
  const extras=["mentors","people","Курс","Хакатон","Встреча"].map(id=>'<div class="custom-row"><strong>'+moduleLabels[id]+'</strong>'+btn("hide:"+id,s.hidden.includes(id)?"Показать":"Скрыть")+'</div>').join("");
  const option=(name,value,label,selected,locked=false)=>'<option value="'+esc(value)+'" '+(selected===value?"selected":"")+(locked?' disabled':'')+'>'+esc(label)+(locked?' · заблокировано':'')+'</option>';
  const wins=state.achievements.filter(a=>a.student===state.me.id&&a.kind==="hackathon_win"&&a.status==="approved");
  const earned=(type,selected)=>wins.map(a=>option(type,"achievement:"+a.id,a.title,selected,!state.rewards.includes(type+":achievement:"+a.id))).join("");
  modal("Персонализация",note("Настройки сохраняются в профиле и применяются сразу. Нельзя скрыть все основные разделы.")+
    form("profile",'<input type="hidden" name="about" value="'+esc(state.me.about)+'"><input type="hidden" name="interests" value="'+esc(state.me.interests)+'"><input type="hidden" name="contact" value="'+esc(state.me.contact||"")+'"><input type="hidden" name="public" value="'+(state.me.public?"1":"0")+'"><input type="hidden" name="settings" id="settings-json">'+
      '<label>Тема<select name="theme"><option value="dark" '+(s.theme==="dark"?"selected":"")+'>Тёмная</option><option value="light" '+(s.theme==="light"?"selected":"")+'>Светлая</option></select></label>'+
      '<label>Стиль интерфейса<select name="font"><option value="standard" '+((s.font||"standard")==="standard"?"selected":"")+'>Минимализм</option><option value="pixel" '+(s.font==="pixel"?"selected":"")+'>Пиксельная игра</option></select></label>'+
      '<label>Акцентный цвет<input type="color" name="accent" value="'+esc(s.accent)+'"></label>'+
      '<label>Обои<select name="wallpaper">'+option("wallpaper","grid","Сетка",s.wallpaper)+option("wallpaper","plain","Однотонные",s.wallpaper)+option("wallpaper","dots","Точки",s.wallpaper)+option("wallpaper","champion","Победное свечение",s.wallpaper,!state.rewards.includes("wallpaper:champion"))+earned("wallpaper",s.wallpaper)+'</select></label>'+
      '<label>Баннер профиля<select name="banner">'+option("banner","default","Минималистичный",s.banner)+option("banner","hackathon-gold","Золото хакатона",s.banner,!state.rewards.includes("banner:hackathon-gold"))+earned("banner",s.banner)+'</select></label>'+
      '<label>Медаль во всех разделах<select name="medal">'+option("medal","","Не показывать",s.medal)+earned("medal",s.medal)+'</select></label>',"Применить оформление")+
    '<h2>Порядок основных разделов</h2>'+rows+'<h2>Дополнительные модули</h2>'+extras);
}
async function updateSettings(next){
  const currentForm=dialogContent.querySelector('form[data-api="profile"]');
  for(const field of ["theme","font","accent","wallpaper","banner","medal"]){
    if(currentForm?.elements[field])next[field]=currentForm.elements[field].value;
  }
  next.hidden=next.hidden.filter(id=>id!=="profile");
  const body=new FormData();
  for(const field of ["about","interests","contact"])body.set(field,state.me[field]);
  body.set("public",state.me.public?"1":"0");body.set("settings",JSON.stringify(next));
  await api("profile",body);state.me.settings=next;applySettings();render();customize();
}
function admin(){
  const requests=state.achievements.filter(a=>a.status==="pending").map(a=>'<article class="application card"><strong>'+esc(a.title)+'</strong><p>'+esc(a.name)+' · '+esc(a.description)+'</p>'+btn("achievement-file:"+a.id,"Файл")+btn("review-achievement:"+a.id,"Одобрить","primary")+btn("reject-achievement:"+a.id,"Отклонить")+'</article>').join("");
  const disputes=state.disputes.filter(d=>d.status==="pending").map(d=>'<article class="application card"><strong>'+esc(d.title)+' · '+esc(d.day)+'</strong><p>'+esc(d.name)+' · '+esc(d.reason)+'</p>'+btn("review-dispute:"+d.id,"Одобрить и отметить","primary")+btn("reject-dispute:"+d.id,"Отклонить")+'</article>').join("");
  const feedback=state.feedback.map(f=>'<article class="application card"><strong>'+(f.kind==="bug"?"Ошибка":f.kind==="question"?"Вопрос":"Идея")+(f.item_title?" · "+esc(f.item_title):"")+' · '+esc(f.name)+'</strong><p>'+esc(f.message)+'</p></article>').join("");
  modal("Управление",'<h2>Заявки на достижения</h2>'+(requests||note("Новых заявок нет"))+'<h2>Оспаривание посещений</h2>'+(disputes||note("Новых обращений нет"))+'<h2>Обратная связь</h2>'+(feedback||note("Сообщений пока нет"))+
    '<h2>Контент</h2>'+btn("launch","Запустить курс или интенсив","primary")+btn("edit","Создать карточку")+cards(state.items)+"<h2>Группы факультетов</h2>"+template+
    form("schedule",input("name","Название группы · совпадение заменит расписание")+upload(".csv"),"Сохранить группу"));
}
function moodleEvents(me){
  const events=[...(me.feed?.events||[]),...me.calendar];
  return [...new Map(events.map(row=>[JSON.stringify(row),row])).values()].sort(([a],[b])=>a.localeCompare(b));
}
function moodleCalendar(){
  const me=state.me, feed=me.feed;
  const feedForm=(action,label,fields="")=>form("calendar/feed",`<input type="hidden" name="action" value="${action}">`+fields,label);
  const connect=note("1. Войди в Moodle и выбери «Экспорт календаря».")+
    '<a href="https://newlms.misis.ru/calendar/export.php" target="_blank" rel="noopener noreferrer">Открыть экспорт в Moodle ↗</a>'+
    note("2. Выбери события курсов и период «Недавние и предстоящие». Нажми «Получить URL календаря».")+
    note("3. Вставь ссылку ниже. Она даёт доступ к календарю. Сервер сохранит её в зашифрованном виде. Не отправляй её в чат.")+
    (state.demo?note("Демо общее для всех пользователей этого компьютера. После проверки отключи подписку."):"")+
    feedForm("connect",feed?"Заменить подписку":"Подключить календарь",'<label>Персональная ссылка<input type="password" name="url" maxlength="4096" required autocomplete="off" placeholder="https://newlms.misis.ru/calendar/…"></label>');
  const upcoming=moodleEvents(me).filter(([s])=>s.slice(0,10)>=state.today);
  modal("Календарь Moodle",'<h2>Каждый день в 06:00 МСК</h2>'+
    note("Первое обновление сразу после подключения. Вручную можно обновлять раз в 5 минут.")+
    (feed?note("Последняя синхронизация · "+fmt(feed.synced)+" МСК")+
      (feed.failed?note("Не удалось обновить календарь. Показываем прошлые события. Повторим в 06:00 МСК."):"")+
      feedForm("refresh","Обновить сейчас")+
      '<details><summary>Изменить подключение</summary>'+connect+feedForm("disconnect","Отключить и удалить подписку")+'</details>':connect)+
    ((feed||me.calendar.length)?'<h2>Предстоящие события</h2>'+(upcoming.map(([s,t])=>note(fmt(s)+" · "+esc(t))).join("")||note("На выбранный период событий нет")):"")+
    '<details><summary>Разовый импорт файла .ics</summary>'+form("calendar",upload(".ics"),"Импортировать")+
    (me.calendar.length?form("calendar","","Очистить файл"):"")+'</details>'+
    '<details><summary>Разовый импорт по токену API</summary>'+note("Только если у тебя уже есть личный токен веб-сервиса. Пароль Moodle сюда вводить нельзя.")+
    form("moodle",'<input type="password" name="token" autocomplete="off" required minlength="32" maxlength="32" placeholder="Токен Moodle">',"Обновить дедлайны")+
    me.deadlines.map(([s,t])=>note(fmt(s)+" · "+esc(t))).join("")+
    (me.deadlines.length?form("moodle",'<input type="hidden" name="clear" value="1">',"Убрать дедлайны"):"")+'</details>');
  updateFeedButtons();
}
let feedTimer;
function updateFeedButtons(){
  clearTimeout(feedTimer);
  if(!dialog.open)return;
  const seconds=Math.max(0,Math.ceil((state.retryAt-Date.now())/1000));
  for(const field of dialogContent.querySelectorAll('form[data-api="calendar/feed"] [name="action"]')){
    if(field.value==="disconnect")continue;
    const button=field.form.querySelector("button");
    button.dataset.label ||= button.textContent;
    button.disabled=seconds>0;
    button.textContent=button.dataset.label+(seconds?" · "+Math.floor(seconds/60)+":"+String(seconds%60).padStart(2,"0"):"");
  }
  if(seconds)feedTimer=setTimeout(updateFeedButtons,1000);
}
async function save(path,body,message="Сохранено"){
  const result=await api(path,body);
  if(path==="calendar/feed")message=result.count==null?"Подписка отключена":"Событий в календаре · "+result.count;
  if(path==="moodle"&&!body.has("clear"))message="Дедлайнов Moodle найдено · "+result.count;
  dialog.close();
  await load();
  toast(message);
}
function error(e){
  if(dialog.open){
    dialogContent.querySelector(".error")?.remove();
    const el=document.createElement("p");
    el.className="error";el.textContent=e.message;
    dialogContent.prepend(el);dialog.scrollTop=0;
  }else toast(e.message);
}
async function act(action){
  const [cmd,key]=action.split(":");
  const body=new FormData();
  switch(cmd){
    case "demo-role":
      if(!state.demo)return;
      if(state.admin)sessionStorage.removeItem("demoRole");
      else sessionStorage.setItem("demoRole","teacher");
      location.reload();
      return;
    case "article": return article(key);
    case "feed": return loadFeed();
    case "tag": tag=key;document.getElementById("list").innerHTML=results();return;
    case "section": following=key==="following";section=following?"news":key;category="Все";query="";tag="";break;
    case "clubs": modal("Клубы ITAM",clubCards(clubs()));return;
    case "follow":{
      const club=findItem(key);
      if(club.joined)body.set("cancel","1");
      await api("join/"+key,body);
      await load();
      return clubPage(findItem(key));
    }
    case "visits": return visits(false);
    case "courseVisits": return visits(true);
    case "bookings": return modal("Мои записи",cards(state.items.filter(i=>i.joined&&!["Курс","Клуб"].includes(i.kind))));
    case "services": return modal("Сервисы",'<div class="buttons"><a href="https://newlms.misis.ru/my/">Moodle ↗</a><a href="https://misis.ru/">МИСИС ↗</a><a href="https://itatmisis.ru/">ITAM ↗</a></div>');
    case "achievement": return achievementForm();
    case "applications": return applications();
    case "questionnaire": return questionnaire();
    case "dispute": return disputeForm();
    case "customize": return customize();
    case "person":{
      const p=state.people.find(p=>p.id===Number(key));
      return modal(p.name,'<p class="eyebrow">'+esc(p.grp||"Студент МИСИС")+'</p><p class="body">'+esc(p.about)+'</p><div class="tags">'+p.interests.split(",").filter(Boolean).map(t=>'<span>'+esc(t.trim())+'</span>').join("")+'</div>'+note("Уровень "+(Math.floor(p.xp/100)+1)+" · "+p.xp+" XP")+(p.contact?`<a class="primary" href="https://t.me/${esc(p.contact)}" target="_blank" rel="noopener noreferrer">Написать в Telegram ↗</a>`:""));
    }
    case "mentor-match": return modal("Подбор ментора",'<label>Чему хотите научиться или с чем нужна помощь?<textarea name="query" minlength="3" maxlength="1000" placeholder="Например: хочу собрать backend на Python и подготовиться к стажировке"></textarea></label>'+btn("mentor-search","Подобрать","primary")+note("Подбор по совпадению технологий и направлений, без ИИ.")+'<div id="mentor-results"></div>');
    case "mentor-search": return mentorSearch();
    case "achievement-file":{
      const a=document.createElement("a");a.href=await api("achievement-file/"+key,null,true);
      a.download=state.achievements.find(x=>x.id===Number(key)).filename;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);return;
    }
    case "review-achievement": body.set("status","approved");return save("admin/review-achievement/"+key,body,"Достижение подтверждено, награды выданы");
    case "reject-achievement": body.set("status","rejected");return save("admin/review-achievement/"+key,body,"Заявка отклонена");
    case "review-dispute": body.set("status","approved");return save("admin/review-dispute/"+key,body,"Посещение добавлено");
    case "reject-dispute": body.set("status","rejected");return save("admin/review-dispute/"+key,body,"Обращение отклонено");
    case "hide":{
      const next=structuredClone(settings());
      next.hidden=next.hidden.includes(key)?next.hidden.filter(x=>x!==key):[...next.hidden,key];
      return updateSettings(next);
    }
    case "move":
    case "move-back":{
      const next=structuredClone(settings()),from=next.navOrder.indexOf(key),to=from+(cmd==="move"?-1:1);
      if(to>=0&&to<next.navOrder.length)[next.navOrder[from],next.navOrder[to]]=[next.navOrder[to],next.navOrder[from]];
      return updateSettings(next);
    }
    case "reload": return load();
    case "view": return detail(findItem(key));
    case "admin": return admin();
    case "edit": return edit(findItem(key));
    case "launch": return edit({kind:"Курс",club:Number(key)||null});
    case "schedule": return schedule();
    case "calendar": return moodleCalendar();
    case "cancel": body.set("cancel","1");return save("join/"+key,body,"Запись отменена");
    case "join":{
      const item=findItem(key),hidden=settings().hidden.includes(item.kind)||(item.kind==="Ментор"&&settings().hidden.includes("mentors"));
      if(hidden&&!confirm(`Раздел «${item.kind}» скрыт в твоей персонализации. Записаться всё равно? Запись будет доступна в профиле.`))return;
      return save("join/"+key,body,hidden?"Ты в списке! Запись сохранена в профиле, хотя раздел скрыт":"Ты в списке! Запись в профиле и расписании");
    }
    case "file":{
      const a=document.createElement("a");
      a.href=await api("file/"+key,null,true);
      a.download=state.items.flatMap(i=>i.materials).find(f=>f.id==key).filename;
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);return;
    }
    case "qr":{
      const url=await api("admin/qr/"+key,body,true);
      modal("Отметка на занятии",`<img class="hero" src="${url}" alt="QR посещения">`+note("Покажи участникам. Код действует 5 минут. Новый код заменит текущий.")+btn(action,"Обновить QR"));
      setTimeout(()=>URL.revokeObjectURL(url),300000);return;
    }
    case "scan": return tg.showScanQrPopup({text:"Наведи камеру на QR занятия"},code=>{
      body.set("code",code);save("check",body,"Посещение отмечено").catch(error);return true;
    });
    case "filter":category=key;break;
    case "prev":selected=dateAt(selected,-7);break;
    case "next":selected=dateAt(selected,7);break;
    case "today":selected=state.today;break;
    case "date":selected=key;break;
    case "pause":
      paused=!paused;
      screen.querySelector('[data-do="pause"]').textContent=paused?"▶":"Ⅱ";
      return;
  }
  render();
}
const activityTooltip=document.createElement("div");
activityTooltip.className="activity-tooltip";
activityTooltip.setAttribute("role","tooltip");
activityTooltip.hidden=true;
document.body.append(activityTooltip);
function hideActivityTooltip(){activityTooltip.hidden=true;}
document.addEventListener("pointerover",e=>{
  const day=e.target.closest(".activity-grid .activity-day");
  if(!day)return;
  activityTooltip.textContent=day.dataset.label;
  activityTooltip.hidden=false;
  const box=day.getBoundingClientRect(),tip=activityTooltip.getBoundingClientRect();
  const left=Math.max(8,Math.min(window.innerWidth-tip.width-8,box.left+box.width/2-tip.width/2));
  const above=box.top-tip.height-10;
  activityTooltip.style.left=left+"px";
  activityTooltip.style.top=(above>=8?above:box.bottom+10)+"px";
});
document.addEventListener("pointerout",e=>{if(e.target.closest(".activity-grid .activity-day"))hideActivityTooltip();});
document.addEventListener("pointercancel",hideActivityTooltip);
document.addEventListener("scroll",hideActivityTooltip,true);
document.addEventListener("click",e=>{
  hideActivityTooltip();
  const b=e.target.closest("[data-do]");
  if(b)act(b.dataset.do).catch(error);
});
document.addEventListener("submit",async e=>{
  const f=e.target;
  if(!f.dataset.api)return;
  e.preventDefault();
  f.querySelector("button").disabled=true;
  try{
    if(f.querySelector("#settings-json")){
      const next=structuredClone(settings());
      for(const key of ["theme","font","accent","wallpaper","banner","medal"])next[key]=f.elements[key].value;
      f.elements.settings.value=JSON.stringify(next);
    }
    await save(f.dataset.api,new FormData(f),f.dataset.api==="check"?"Посещение отмечено":"Сохранено");
  }
  catch(err){
    if(f.dataset.api==="calendar/feed")await load();
    error(err);
  }
  finally{
    f.querySelector("button").disabled=false;
    if(f.dataset.api==="calendar/feed")updateFeedButtons();
  }
});
document.addEventListener("input",e=>{
  if(e.target.id==="query"){
    query=e.target.value;
    if(page()==="events"){const list=document.getElementById("list");list.innerHTML=results();photos(list);}
  }
});
window.onhashchange=()=>{
  dialog.close();category="Все";query="";selected=null;window.scrollTo(0,0);load();
};
setInterval(()=>{
  if(state?.me.feed&&!document.hidden&&!dialog.open&&page()==="today")load();
},300000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!dialog.open&&!screen.querySelector("#message")?.value)load();});
checkIn.innerHTML=icon("qr");
checkIn.onclick=()=>modal("Отметить посещение",(tg?.isVersionAtLeast("6.4")?btn("scan","Сканировать QR","primary"):"")+note("Загрузи фото QR с занятия или отправь его боту в личку.")+form("check",upload("image/*","Фото QR"),"Отметиться"));
screen.textContent="Загружаем расписание…";
load();
