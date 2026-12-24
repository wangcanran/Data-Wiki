"use strict";
const F=[["name","中文正称"],["english","英文名"],["aliases","其他名称"],["definition","定义"],["references","参考文献"]],R={expert:"编写者",reviewer:"审定者",admin:"管理员"},$=s=>document.querySelector(s),M=$("#main"),D=$("#dialog"),B=$("#dialog-body");
let me=null,term=null,parentRevision=null;
const e=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])),enc=encodeURIComponent;
function go(s){location.hash=s}
let toastTimer;
function hideToast(){
  clearTimeout(toastTimer);
  $("#toast").classList.remove("show");
  $("#toast a")?.remove()
}
function toast(s,href){
  if(D.open){$("#dialog-error").textContent=s;return}
  const t=$("#toast");
  hideToast();
  t.textContent=s;
  if(href){
    const link=document.createElement("a");
    link.href=href;link.textContent="查看修订 →";t.append(link)
  }
  t.classList.add("show");
  toastTimer=setTimeout(hideToast,href?8000:2200)
}
async function api(p,o={}){const signal=o.method?undefined:view.signal;let r=await fetch("/api"+p,{credentials:"same-origin",signal,...o,headers:{"Content-Type":"application/json",...(o.headers||{})}}),d={};try{d=await r.json()}catch{}signal?.throwIfAborted();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"请检查输入内容和字数是否符合要求");return d}
function head(t,d){return `<div class="page-head"><div><h1>${t}</h1><p class="lead">${d}</p></div></div>`}
function pill(t){
  if(t.active===0)return '<span class="pill">已移出目录</span>';
  if(t.pending)return `<span class="pill amber">待审定 · ${t.pending}</span>`;
  if(!t.definition)return '<span class="pill amber">待补定义</span>';
  if(t.approved_version===t.version)return '<span class="pill green">已审定</span>';
  return t.version===1?'<span class="pill blue">原表收录</span>':'<span class="pill blue">已更新</span>'
}
function rows(a){return a.length?`<div class="term-list">${a.map(t=>`<div class="term-row"><span class="id">#${t.id}</span><a href="#term/${t.id}">${e(t.name)}</a><span class="en">${e(t.english||"英文名待补")}</span><span class="def">${e(t.definition||"定义待补充")}</span><span class="status">${pill(t)}</span></div>`).join("")}</div>`:'<div class="empty">没有匹配词条</div>'}
function rects(items,x,y,w,h){
  if(items.length===1)return [{tile:items[0],x,y,w,h}];
  const total=items.reduce((n,t)=>n+Number(t.dataset.count),0);
  let sum=0,k=0;
  // Cut along the longer side at the closest available half of the total weight.
  while(k<items.length-1){
    const next=sum+Number(items[k].dataset.count);
    if(k&&Math.abs(next-total/2)>=Math.abs(sum-total/2))break;
    sum=next;
    k++;
  }
  const a=items.slice(0,k),b=items.slice(k),ratio=sum/total;
  return w>=h
    ? [...rects(a,x,y,w*ratio,h),...rects(b,x+w*ratio,y,w*(1-ratio),h)]
    : [...rects(a,x,y,w,h*ratio),...rects(b,x,y+h*ratio,w,h*(1-ratio))]
}
function fitMatrix(grid){
  const w=grid.clientWidth,h=grid.clientHeight;
  if(!w||!h||!grid.childElementCount)return;
  for(const r of rects([...grid.children],0,0,w,h)){
    const t=r.tile;
    Object.assign(t.style,{left:r.x/w*100+"%",top:r.y/h*100+"%",width:r.w/w*100+"%",height:r.h/h*100+"%"});
    t.dataset.area=r.w<135||r.h<66||r.w*r.h<13000?"small":"large";
    const narrow=r.w<36||r.h<36;
    t.classList.toggle("narrow",narrow);
  }
}
const matrixObserver=new ResizeObserver(entries=>{
  for(const entry of entries)fitMatrix(entry.target)
});
function matrixTiles(items,kind){
  const ordered=[...items].sort((a,b)=>b.count-a.count);
  return `<div class="matrix-grid ${kind}">${ordered.map(v=>{
    const label=v.label||v.name.replace(/^[\d.]+\s*/,"");
    const description=e(label)+"，"+v.count+" 个词条";
    const action=v.group?`data-group="${v.group.id}"`:`data-matrix-category="${enc(v.name)}"`;
    return `<button class="matrix-tile" data-count="${v.count}" data-label="${e(label)}"
      data-review="${v.group?.kind==="review"?"yes":""}" title="${description}" aria-label="${description}" ${action}>
      <b>${e(label)}</b><span>${v.count} 个词条</span></button>`
  }).join("")}</div>`
}
function observeMatrix(){
  const grid=$(".matrix-grid");
  fitMatrix(grid);
  matrixObserver.observe(grid)
}
async function home(){
  const [d,s,h]=await Promise.all([api("/terms?limit=12"),api("/stats"),api("/hierarchy")]);
  const cats=Object.values(h.categories).map(c=>({name:c.name,count:c.count}));
  M.innerHTML=`<div class="page-head"><div><h1>数据库与大数据名词</h1><p class="lead">词条共创平台　/　20261018 版名词表</p></div><button class="btn primary" data-go="terms">浏览全部词条 →</button></div>
  <div class="stats"><button class="stat" data-go="terms"><b>${s.total.toLocaleString()}</b>收录词条</button><div class="stat"><b>${s.categories}</b>词条分类</div><div class="stat"><b>${h.total_groups??h.target_groups}</b>中间分类</div><button class="stat" data-go="terms?status=missing"><b>${s.missing_definitions}</b>待补定义</button></div>
  <div class="section-title"><h2>分类导航</h2><p class="area-help">选择一个大类，继续浏览其中的中间分类</p></div>
  ${matrixTiles(cats,"category-matrix")}
  <div class="section-title"><h2>词条速览</h2><button class="btn small" data-go="terms">全部词条 →</button></div><div id="listbody">${rows(d.items)}</div>`
  observeMatrix()
}
async function categoryMatrix(category){
  const h=await api("/hierarchy"),c=h.categories[category];
  if(!c){M.innerHTML='<section class="card">未找到该分类<button class="btn" data-go="home">返回首页</button></section>';return}
  M.innerHTML=`<div class="crumb"><button data-go="home">分类导航</button>　›　${e(category.replace(/^[\d.]+\s*/,""))}</div>
    <div class="page-head"><div><h1>${e(category.replace(/^[\d.]+\s*/,""))}</h1><p class="lead">${c.groups.filter(g=>g.kind!=="review").length} 个中间分类 · ${c.count} 个词条${c.groups.some(g=>g.kind==="review")?" · 含待确认词条":""}</p></div></div>
    <div class="section-title"><h2>选择中间分类</h2>${c.groups.filter(g=>g.kind==="review").map(g=>`<button class="btn small" data-group="${g.id}">待确认 · ${g.count} 条</button>`).join("")||'<p class="area-help">点击方框查看该分类下的词条</p>'}</div>
    ${matrixTiles(c.groups.map(g=>({name:g.name,label:g.name,count:g.count,group:g})),"middle-matrix")}`
  observeMatrix()
}
function reviewNote(items,unassigned=false){
  if(!items?.length)return "";
  return `<section class="review-note" aria-label="分类复核提示">
    <b>${unassigned?"中间分类待确认":"归类复核建议"}</b>
    ${items.map(x=>`<div>${x.term_id?`<a href="#term/${x.term_id}">#${x.term_id}　${e(x.name)}</a>`:""}
      <p>${e(x.reason)}</p><p>建议　${e(x.suggestion)}</p></div>`).join("")}
  </section>`
}
async function listing(cat="",q="",p=1,st="",groupId=0){
  const prev=$("#q");
  const d=await api("/terms?"+new URLSearchParams({category:cat,group_id:groupId,q,page:p,limit:50,status:st}));
  const cursor=prev&&document.activeElement===prev?prev.selectionStart:null;
  if(cursor!==null&&prev.value!==q)return;
  const parent=d.group_category||cat;
  const shortName=parent.replace(/^[\d.]+\s*/,"");
  const title=d.group_name||shortName||"全部词条";
  const crumb=parent?`<div class="crumb"><button data-go="home">分类导航</button>　›　
    <button data-matrix-category="${enc(parent)}">${e(shortName)} · 分类矩阵</button></div>`:"";
  const groupOption=groupId?`<option selected data-group-id="${groupId}" value="group/${groupId}">当前主题 · ${e(title)}</option>`:"";
  M.innerHTML=crumb+head(e(title),d.total+" 个词条 · "+e(d.group_scope||"按 Excel 序号排列"))+
    reviewNote(d.group_reviews,d.group_kind==="review")+`
    <div class="toolbar">
      <input id="q" aria-label="在列表中搜索" value="${e(q)}" placeholder="${groupId?"在当前主题内搜索":"搜索名称、英文、别名或定义"}">
      <select id="cat" aria-label="分类">${groupOption}<option value="">全部分类</option>
        ${d.categories.map(c=>`<option value="${e(c.name)}" ${c.name===cat?"selected":""}>${e(c.name)} (${c.count})</option>`).join("")}
      </select>
      <select id="st" aria-label="定义状态"><option value="">全部状态</option>
        <option value="missing" ${st==="missing"?"selected":""}>待补定义</option>
        <option value="complete" ${st==="complete"?"selected":""}>已有定义</option>
      </select>
      <span class="pill">${d.total} 条</span>
    </div>
    <div id="listbody">${rows(d.items)}</div>
    <div class="pages">第 ${p} / ${Math.max(1,Math.ceil(d.total/50))} 页
      <button class="btn small" data-p="${p-1}" ${p<=1?"disabled":""}>上一页</button>
      <button class="btn small" data-p="${p+1}" ${p*50>=d.total?"disabled":""}>下一页</button>
    </div>`;
  if(cursor!==null){$("#q").focus({preventScroll:true});$("#q").setSelectionRange(cursor,cursor)}
}
function val(t,k){return k==="references"?t.references:t[k]}
function marked(text,parts){if(!parts)return e(text||"");return parts.map(p=>p.red?'<span class="red-mark">'+e(p.text)+'</span>':e(p.text)).join("")}
const reviewOptions={
  approve:["通过并发布","更新正文，其他基于旧版的待审稿将失效。","确认发布","已发布新版本"],
  return:["退回修改","请原作者补充或修改后再提交。","确认退回","已退回，等待作者修改"],
  reject:["拒绝本次申请","保留记录，作者只能另提新申请。","确认拒绝","已拒绝，本次申请已结束"]
};
function reviewForm(r){
  return `<fieldset class="review-form"><legend>审定结果</legend>
    <div class="review-options">${Object.entries(reviewOptions).map(([key,[title,desc]])=>`
      <label><input type="radio" name="decision-${r.id}" value="${key}"><span><b>${title}</b><small>${desc}</small></span></label>`).join("")}</div>
    <label class="decision-note">审定意见<textarea id="note${r.id}" rows="2" maxlength="3000" placeholder="请填写审定依据或修改建议（至少 3 个字）"></textarea></label>
    <button class="btn primary" data-dec data-id="${r.id}" disabled>提交审定结果</button>
  </fieldset>`
}
function revision(r){
  const own=r.author_id===me?.id;
  const diff=Object.entries(r.changes).map(([k,v])=>`<div class="revision-field"><b>${F.find(x=>x[0]===k)?.[1]}</b><span class="old">${e(r.before[k]||"未填写")}</span><span class="new">${e(v||"清空此项")}</span></div>`).join("");
  let action="",hint="";
  if(r.status==="pending"){
    if(own)hint="等待其他审定者处理，你不能审定自己的申请。";
    else if(["reviewer","admin"].includes(me?.role))action=reviewForm(r);
    else hint="等待审定者处理。"
  }else if(r.status==="returned"){
    if(own)action=`<button class="btn primary small" data-parent="${r.id}" data-entry="${r.term_id}">继续修改</button>`;
    else hint="已退回，等待原作者修改后重新提交。"
  }else if(r.status==="resubmitted")hint="原稿已退回，后续请查看新稿 #"+r.next_revision_id+"。";
  else if(r.status==="rejected")hint="本次申请已结束。如有新依据，可另提修订。";
  else if(r.status==="stale")hint=r.term_active?"词条已更新至 v"+r.current_version+"，请核对最新正文后另提修订。":"词条已移出目录，此稿已失效。";
  else if(r.status==="approved")hint="已发布为 v"+(r.base_version+1)+"。";
  return `<article class="revision-card ${r.status}" data-revision="${r.id}">
    <h3>${revisionLabels[r.status]} <span class="user-name">修订 #${r.id} · ${e(r.author)} · 基于 v${r.base_version}${r.parent_revision_id?" · 由 #"+r.parent_revision_id+" 修改后重提":""}</span></h3>
    ${r.previous_note?`<p class="reason">上次退回意见　${e(r.previous_note)}</p>`:""}
    <p class="reason">修订理由　${e(r.reason)}</p>${diff}
    ${r.reviewer_note?`<p class="reason">审定意见（${e(r.reviewer)}）　${e(r.reviewer_note)}</p>`:""}
    ${hint?`<p class="revision-hint">${hint}</p>`:""}${action}</article>`
}
function voting(b){
  const canResolve=me?.role==="admin";
  return `<div class="ballot open"><p>${e(b.reason)}</p><b>支持删除 ${b.remove_votes} 票　·　支持保留 ${b.keep_votes} 票</b>
    <div class="votes">${me?`<button class="btn" data-vote="remove" data-id="${b.id}">支持删除</button><button class="btn" data-vote="keep" data-id="${b.id}">支持保留</button>
      ${canResolve?`<button class="btn danger" data-resolve="approve" data-id="${b.id}">确认删除</button><button class="btn primary" data-resolve="reject" data-id="${b.id}">确认保留</button>`:""}`:'<button class="btn" data-login>登录后投票</button>'}</div></div>`
}
function ballot(t){
  const b=t.ballots.find(x=>x.status==="open");
  return `<section class="card"><h2>删除投票</h2><p class="lead">成员可投票表达意见，只有管理员能最终决定删除或保留词条。</p>
    ${b?voting(b):!t.active?"":`<div class="votes">${me?`<button class="btn" data-propose="${t.id}">发起删除提议</button>`:'<button class="btn" data-login>登录后发起提议</button>'}</div>`}
    ${t.ballots.filter(x=>x.status!=="open").map(x=>`<div class="ballot closed">历史表决 · ${x.status==="approved"?"已删除":"保留"}　${e(x.reason)}</div>`).join("")}</section>`
}
function isOriginalField(t,i){
  const key=F[i][0];
  return String(t[key]??"")===String(t.source?.[key]??"")
}
function fieldText(t,i){
  const value=t[F[i][0]];
  return isOriginalField(t,i)?marked(value,t.source.red_marks?.[i]):e(value)
}
function article(t,related){
  const src=t.source;
  return `<div class="entry-content"><div class="article">
    <section class="card"><h2>定义<small>${isOriginalField(t,3)?"名词表原文":"审定稿"}</small></h2>
      <div class="value" data-v="definition">${fieldText(t,3)||'<span class="missing">原表暂缺定义，可申请修订补充。</span>'}</div>
      <div class="aliases"><span>其他名称</span>${fieldText(t,2)||"暂无"}</div>
    </section>
    <section class="card"><h2>参考文献</h2><div class="refs">${fieldText(t,4).split(/\r?\n/).filter(Boolean).map((v,i)=>`<div><b>[${i+1}]</b><span>${v}</span></div>`).join("")||"原表暂未列出参考文献"}</div></section>
  </div><aside>
    <section class="card info"><h2>词条信息</h2><dl>
      <dt>原表序号</dt><dd>#${t.id}</dd><dt>分类号</dt><dd>${e(t.category.split(" ")[0])}</dd>
      <dt>原表类型</dt><dd>${e(src.type||"未填写")}</dd>
      ${me?`<dt>原编写者</dt><dd>${e(src.author||"未填写")}</dd><dt>原审定者</dt><dd>${e(src.reviewer||"未填写")}</dd>`:""}
    </dl>${t.classification_reason?`<details class="classification-reason"><summary>归类依据</summary><p>${e(t.classification_reason)}</p></details>`:""}
    <div class="source-meta">《数据库与大数据名词》<br>20261018 版 · 第 ${src.source_row} 行</div></section>
    ${related.length?`<section class="card"><h2>同类词条</h2><div class="peers">${related.map(x=>`<a href="#term/${x.id}">${e(x.name)}</a>`).join("")}</div></section>`:""}
  </aside></div>`
}
async function termPage(id,hist=false,resume=0,focusRevision=0){
  const t=await api("/terms/"+id);
  const [h,revs,others]=await Promise.all([
    hist&&me?api("/terms/"+id+"/history"):null,
    !hist&&me?api("/terms/"+id+"/revisions"):{items:[]},
    !hist&&t.group?.kind==="topic"?api("/terms?limit=6&group_id="+t.group.id):{items:[]}
  ]);
  if(view.signal.aborted)return;
  term=t;
  parentRevision=null;
  const discussion=`<section class="card" id="discussion"><h2>修订讨论</h2>${me?revs.items.map(revision).join("")||'<p class="lead">暂无修订申请</p>':'<button class="btn" data-login>登录后查看修订申请</button>'}</section>`;
  const act=!t.active?"":hist?`<button class="btn primary" data-term="${id}">返回词条</button>`:me?'<button class="btn primary" data-edit>申请修订</button>':'<button class="btn primary" data-login>登录后申请修订</button>';
  const content=hist?(me?historyView(h):'<section class="card"><h2>版本历史</h2><p>登录后查看原表审定意见和共创记录。</p><button class="btn primary" data-login>登录</button></section>'):
    (t.classification_review?reviewNote([t.classification_review],t.group.kind==="review"):"")+
    article(t,others.items.filter(x=>x.id!==t.id).slice(0,5))+discussion+ballot(t);
  M.innerHTML=`<div class="crumb"><button data-go="home">数据库与大数据名词</button>　›　${e(t.branch.replace(/^[\d.]+\s*/,""))}　›　<button data-category="${e(t.category)}">${e(t.category.replace(/^[\d.]+\s*/,""))}</button>${t.group?`　›　<button data-group="${t.group.id}">${e(t.group.name)}</button>`:""}</div>
    <div class="page-head entry-head"><div><div class="entry-title"><h1>${fieldText(t,0)}</h1>${pill(t)}</div><div class="english">${fieldText(t,1)||"英文名待补充"}</div></div><div class="head-actions">${act}</div></div>
    <div class="tabs"><button class="${hist?"":"selected"}" data-term="${id}">词条正文</button>
      <button class="${hist?"selected":""}" data-history="${id}">版本历史与原表意见</button>
      ${hist?"":`<button data-discuss>修订讨论${t.pending?" ("+t.pending+")":""}</button>`}
      <small>当前版本 v${t.version}</small></div>${content}`;
  if(focusRevision&&!hist&&me){
    const card=$("#discussion [data-revision='"+focusRevision+"']");
    if(!card)return toast("未找到对应的修订记录");
    card.classList.add("notice-target");
    card.tabIndex=-1;
    card.focus({preventScroll:true});
    card.scrollIntoView({block:"start"});
    if(revs.items.some(r=>r.id===focusRevision&&r.author_id===me.id&&r.decided_at)){
      try{
        await api("/me/notifications/"+focusRevision+"/read",{method:"POST"});
        loadNotices()
      }catch{toast("已打开修订，通知未能标为已读")}
    }
  }else if(resume&&!hist){
    history.replaceState(null,"","#term/"+id);
    parentRevision=revs.items.find(r=>r.id===resume&&r.author_id===me?.id&&r.status==="returned"&&r.base_version===t.version);
    if(!parentRevision||!t.active)return toast("此稿已无法续改，请查看最新修订记录");
    edit()
  }
}
function historyView(h){let s=term.source;return `<section class="card"><h2>版本历史</h2><p class="lead">原表意见归入 Excel 导入版本。</p>${h.items.slice(1).reverse().map(v=>`<div class="history-item"><h3>v${v.version} · 修订已发布</h3><p class="source-meta">编写者 ${e(v.author)} · 审定者 ${e(v.reviewer)}<br>修订理由：${e(v.reason)}<br>审定意见：${e(v.review_note)}</p>${F.filter(([k])=>v[k]!==undefined).map(([k,n])=>`<div class="revision-field"><b>${n}</b><span>${e(v[k])}</span></div>`).join("")}</div>`).join("")||'<p class="empty">暂无已发布新版本</p>'}<div class="history-item"><h3>v1 · Excel 原表 · 第 ${s.source_row} 行</h3><p>类型 ${e(s.type||"未填写")} · 编写者 ${e(s.author||"未填写")} · 原审定者 ${e(s.reviewer||"未填写")}</p>${s.revision_note?`<p>原表修订意见：${e(s.revision_note)}</p>`:""}${s.review_note?`<div class="review-original">原表审定意见<br>${e(s.review_note)}</div>`:""}<button class="btn small" data-source>查看原表各字段原文</button><div id="source-data" hidden>${F.map(([k,n])=>`<div class="revision-field"><b>${n}</b><span>${marked(val(s,k),s.red_marks?.[F.findIndex(x=>x[0]===k)])||"未填写"}</span></div>`).join("")}</div></div></section>`}
const revisionLabels={pending:"待审定",returned:"待作者修改",resubmitted:"已重新提交",approved:"已发布",rejected:"已拒绝",stale:"已失效",all:"全部状态"};
async function queue(page=1,status="pending",mine=false){
  if(!me){M.innerHTML=head("修订讨论","登录后查看共享申请。")+'<section class="card"><button class="btn" data-login>登录</button></section>';return}
  if(!Object.keys(revisionLabels).includes(status))status="pending";
  const d=await api("/revisions?"+new URLSearchParams({status,limit:50,page,mine}));
  const path="revisions?status="+status+(mine?"&mine=1":"")+"&page=";
  if(!d.items.length&&page>1){
    history.replaceState(null,"","#"+path+Math.max(1,Math.ceil(d.total/50)));
    return route()
  }
  M.innerHTML=head("修订讨论","所有成员可查看修订记录。只有审定通过后，词条正文才会更新。")+
    `<div class="toolbar"><label>申请人　<select id="revision-scope"><option value="all">全部成员</option><option value="mine" ${mine?"selected":""}>我提交的</option></select></label>
     <label>修订状态　<select id="revision-status">
       ${Object.entries(revisionLabels).map(([key,label])=>`<option value="${key}" ${key===status?"selected":""}>${label}</option>`).join("")}
     </select></label><span class="pill">${d.total} 份</span>
     ${d.to_edit?`<button class="btn small" data-go="revisions?status=returned&mine=1">待我修改（${d.to_edit}）</button>`:""}</div>`+
    (d.items.map(r=>`<section class="card"><button class="btn small" data-term="${r.term_id}">#${r.term_id}　${e(r.term_name)}</button>${revision(r)}</section>`).join("")||'<div class="card empty">当前状态下没有修订申请</div>')+
    `<div class="pages">第 ${page} 页<button class="btn small" data-go="${path}${page-1}" ${page<=1?"disabled":""}>上一页</button>
    <button class="btn small" data-go="${path}${page+1}" ${page*50>=d.total?"disabled":""}>下一页</button></div>`
}
async function ballotList(){
  const d=await api("/ballots");
  M.innerHTML=head("删除投票","成员可投票表达意见，只有管理员能最终决定删除或保留词条。")+
    (d.items.map(b=>`<section class="card"><button class="btn small" data-term="${b.term_id}">#${b.term_id}　${e(b.term_name)}</button>${voting(b)}</section>`).join("")||'<section class="card empty">无进行中的投票</section>')
}
const inviteStates={all:"全部",unused:"未使用",used:"已使用",expired:"已过期"};
const inviteTime=seconds=>new Date(seconds*1000).toLocaleString("zh-CN",{
  year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false
});
function inviteRow(item){
  const colour={used:"blue",unused:"green",expired:""}[item.status];
  const code=item.invite?`<code class="invite-value">${e(item.invite)}</code>`:
    item.code_hint?`原码暂时无法读取<small>末六位 ${e(item.code_hint)}</small>`:`旧版 #${item.id}<small>原码未保存</small>`;
  const action=item.status!=="unused"?"—":item.invite?
    '<button class="btn small" data-copy-row>复制</button>':
    `<button class="btn small" data-new-role="${e(item.role)}">生成同角色新码</button>`;
  const recipient=item.used_by?`${e(item.used_by)}<small>${e(item.used_username)}</small>`:
    (item.status==="used"?"未记录":"—");
  return `<tr>
    <td data-label="邀请码">${code}</td>
    <td data-label="角色">${R[item.role]}</td>
    <td data-label="状态"><span class="pill ${colour}">${inviteStates[item.status]}</span></td>
    <td data-label="生成信息">${inviteTime(item.created_at)}<small>${e(item.created_by)}</small></td>
    <td data-label="到期时间">${inviteTime(item.expires_at)}</td>
    <td data-label="使用人">${recipient}${item.used_at?`<small>${inviteTime(item.used_at)}</small>`:""}</td>
    <td data-label="操作">${action}</td>
  </tr>`
}
let inviteRequest=0;
async function inviteList(status="all",page=1){
  const panel=$("#invite-list");
  if(!panel)return;
  const request=++inviteRequest;
  const data=await api("/admin/invites?"+new URLSearchParams({status,page,include_codes:true}));
  if(request!==inviteRequest||!panel.isConnected)return;
  panel.dataset.status=status;
  panel.dataset.page=data.page;
  const pages=Math.ceil(data.total/data.limit);
  panel.innerHTML=`<div class="invite-filters" role="group" aria-label="邀请码状态">
    ${Object.entries(inviteStates).map(([key,label])=>`<button aria-pressed="${status===key}" data-invite-filter="${key}">${label} <b>${data.counts[key]}</b></button>`).join("")}
    <button class="btn small" data-refresh-invites>刷新</button></div>
    ${data.items.length?`<table class="invite-table" aria-label="邀请码列表">
    <thead><tr><th>邀请码</th><th>角色</th><th>状态</th><th>生成时间 / 创建人</th><th>到期时间</th><th>使用人 / 时间</th><th>操作</th></tr></thead>
    <tbody>${data.items.map(inviteRow).join("")}</tbody></table>`:
    `<p class="empty">${data.counts.all?"没有符合此状态的邀请码":"尚未生成邀请码"}</p>`}
    ${data.items.some(i=>!i.code_hint)?'<p class="source-meta">旧版未保存原码。生成新码不会作废旧码，已发出的有效码仍可用于注册。</p>':""}
    ${pages>1?`<div class="pages"><button class="btn small" data-invite-page="${data.page-1}" ${data.page===1?"disabled":""}>上一页</button>
      第 ${data.page} / ${pages} 页<button class="btn small" data-invite-page="${data.page+1}" ${data.page===pages?"disabled":""}>下一页</button></div>`:""}`
}
function showInvite(item,isNew=false){
  const status=item.status||"unused";
  modal(isNew?"邀请码已生成":"查看邀请码",`
    <p>${R[item.role]} · ${inviteStates[status]} · ${item.expires_at?inviteTime(item.expires_at)+" 到期":"7 天内有效"}</p>
    <div class="invite-code"><input id="invite-code" readonly aria-label="完整邀请码" value="${e(item.invite)}">
      ${status==="unused"?'<button class="btn primary" data-copy-invite>复制</button>':""}</div>
    <p role="status" id="invite-feedback">${status==="unused"?"仅可注册一次，请单独发给受邀人。":"此邀请码已失效，不能再次注册。"}</p>`)
}
D.addEventListener("close",()=>{if($("#invite-code"))B.replaceChildren()});
async function admin(){
  if(me?.role!=="admin"){M.innerHTML='<section class="card">需要管理员权限</section>';return}
  const u=await api("/admin/users");
  M.innerHTML=head("账号与邀请","邀请编写者和审定者加入社区，管理成员账号。")+`
    <section class="card invite-card">
      <div class="invite-head"><h2>邀请码</h2>
        <div class="toolbar"><select id="invite-role" aria-label="邀请角色">
          <option value="expert">编写者</option><option value="reviewer">审定者</option>
        </select><button class="btn primary" data-invite>生成邀请码</button></div>
      </div>
      <div id="invite-list"><p class="lead">正在读取邀请记录…</p></div>
    </section>
    <section class="card"><h2>成员列表</h2>${u.items.map(x=>`<div class="member-row">
      <div><b>${e(x.display_name)}</b><small>${e(x.username)}</small></div>
      <span>${R[x.role]}</span>${x.id===me.id?'<span class="source-meta">当前账号</span>':
      `<button class="btn small" data-toggle-user="${x.id}" data-active="${x.active}">${x.active?"停用":"启用"}</button>`}
    </div>`).join("")}</section>`;
  try{await inviteList()}catch(err){
    if(err.name!=="AbortError"&&$("#invite-list"))$("#invite-list").innerHTML='<p class="lead">邀请码列表加载失败，请确认后端已更新。</p><button class="btn small" data-refresh-invites>重试</button>'
  }
}
let view=new AbortController();
async function route(){
  closeNotices();
  if(D.open&&$("#invite-code"))D.close();
  matrixObserver.disconnect();
  clearTimeout(window.qtimer);
  clearTimeout(window.stimer);
  view.abort();
  view=new AbortController();
  const [path,query]=location.hash.slice(1).split("?"),[pg,arg]=(path||"home").split("/"),params=new URLSearchParams(query);
  nav(pg==="matrix"?"home":["term","history","category","group"].includes(pg)?"terms":pg);
  parentRevision=null;
  try{
    if(pg==="matrix")return await categoryMatrix(decodeURIComponent(arg||""));
    if(pg==="terms"||pg==="category"||pg==="group"){
      const q=params.get("q")||"";
      if(document.activeElement!==$("#search"))$("#search").value=q;
      return await listing(pg==="category"?(arg?decodeURIComponent(arg):""):"",q,Math.max(1,parseInt(params.get("page"))||1),params.get("status")||"",pg==="group"?+arg:0)
    }
    $("#search").value="";
    if(pg==="term"||pg==="history")return await termPage(+arg,pg==="history",Number(params.get("resume")),Number(params.get("revision")));
    if(pg==="revisions")return await queue(Math.max(1,parseInt(params.get("page"))||1),params.get("status")||"pending",params.get("mine")==="1");
    if(pg==="ballots")return await ballotList();
    if(pg==="admin")return await admin();
    return await home()
  }catch(x){
    if(x.name!=="AbortError")M.innerHTML=`<section class="card">页面加载失败：${e(x.message)} <button class="btn" data-go="home">返回首页</button></section>`
  }
}
function filterList(page){
  const cat=$("#cat").value;
  const groupId=$("#cat").selectedOptions[0]?.dataset.groupId;
  const path=groupId?"group/"+groupId:cat?"category/"+enc(cat):"terms";
  const url=path+"?"+new URLSearchParams({q:$("#q").value,status:$("#st").value,page:page||1});
  if(page)return go(url);
  history.replaceState(null,"","#"+url);
  return route()
}
function modal(title,body){$("#dialog-error").textContent="";B.innerHTML=`<div class="modal-inner"><div class="section-title"><h2>${title}</h2><button class="btn small" data-close>关闭</button></div>${body}</div>`;D.showModal()}
function login(){modal("登录共创平台",'<form id="auth-form" class="modal-form" method="post"><label>账号<input name="username" autocomplete="username" required></label><label>密码<input name="password" type="password" autocomplete="current-password" required></label><button type="button" class="btn" data-register>邀请码注册</button> <button type="submit" class="btn primary" data-loginsubmit>登录</button></form>')}
function register(){
  modal("创建社区账号",`<form id="auth-form" class="modal-form" method="post">
    <label>邀请码<input name="invite" required></label>
    <label>账号名<input name="username" minlength="3" required></label>
    <label>显示名称<input name="display_name" required></label>
    <label>密码（至少 12 位）<input name="password" type="password" minlength="12" autocomplete="new-password" required></label>
    <label>确认密码<input id="confirm-password" type="password" autocomplete="new-password" aria-describedby="dialog-error" required></label>
    <button type="button" class="btn" data-login>返回</button> <button type="submit" class="btn primary" data-regsubmit>注册</button>
  </form>`);
  const confirmation=$("#confirm-password");
  $("#auth-form").addEventListener("input",ev=>{
    if(ev.target.type==="password"&&confirmation.hasAttribute("aria-invalid")){
      confirmation.removeAttribute("aria-invalid");
      $("#dialog-error").textContent=""
    }
  })
}
let noticeRequest=0,noticeCache="",knownNotices=new Set();
function closeNotices(){
  $("#notice-panel").hidden=true;
  $("#notice-toggle").setAttribute("aria-expanded","false")
}
function resetNotices(){
  ++noticeRequest;
  noticeCache="";
  knownNotices.clear();
  if($("#toast a"))hideToast();
  closeNotices();
  $("#notices").hidden=!me;
  $("#notice-count").textContent="";
  $("#notice-toggle").setAttribute("aria-label","审定通知");
  $("#notice-list").textContent="正在读取…"
}
async function loadNotices(){
  if(!me)return;
  const request=++noticeRequest;
  try{
    const data=await api("/me/notifications",{signal:null});
    if(request!==noticeRequest)return;
    if(data.user_id!==me?.id){resetNotices();return}
    const key=JSON.stringify(data);
    if(key===noticeCache)return;
    const first=data.items[0];
    const incoming=noticeCache&&data.unread>0&&!knownNotices.has(first.revision_id);
    knownNotices=new Set(data.items.map(n=>n.revision_id));
    noticeCache=key;
    $("#notice-count").textContent=data.unread>99?"99+":data.unread||"";
    $("#notice-toggle").setAttribute("aria-label","审定通知"+(data.unread?"，"+data.unread+" 条未读":""));
    const outcomes={approved:"已发布",returned:"退回修改",rejected:"已拒绝"};
    $("#notice-list").innerHTML=data.items.map(n=>`
      <a class="notice-item ${n.read_at?"":"unread"}" href="#term/${n.term_id}?revision=${n.revision_id}">
        <strong>${e(n.term_name)}</strong><b class="${n.status}">${outcomes[n.status]}</b>
        <span>${e(n.reviewer)}　${e(n.note)}</span>
        <small>修订 #${n.revision_id} · ${inviteTime(Date.parse(n.decided_at+"Z")/1000)}${n.read_at?"":" · 未读"}</small>
      </a>`).join("")||'<p>暂无审定通知</p>';
    if(incoming&&!D.open&&$("#notice-panel").hidden){
      toast("《"+first.term_name.slice(0,24)+"》"+outcomes[first.status],"#term/"+first.term_id+"?revision="+first.revision_id)
    }
  }catch{
    if(request!==noticeRequest)return;
    resetNotices();
    $("#notice-list").textContent="通知读取失败，请稍后重试"
  }
}
function checkNotices(){if(!document.hidden&&me)loadNotices()}
setInterval(checkNotices,15000);
document.addEventListener("visibilitychange",checkNotices);
window.addEventListener("focus",checkNotices);
async function refresh(){
  try{me=(await api("/me")).user}catch{me=null}
  $("#account").innerHTML=me?`<span>${e(me.display_name[0])}</span><b>${e(me.display_name)} · ${R[me.role]}</b>`:'<span>访</span><b>浏览模式</b>';
  $("#login-prompt").innerHTML=me?e(me.display_name)+" · "+R[me.role]+'<button data-logout>退出登录</button>':'访客可阅读词条，登录后可提交修订和参与投票。<button data-login>登录或邀请码注册 →</button>';
  resetNotices();loadNotices();await counts()
}
async function counts(){try{const s=await api("/stats",{signal:null});$("#pending-count").textContent=s.pending_revisions||"";$("#ballot-count").textContent=s.open_ballots||""}catch{}}
function nav(pg){document.querySelectorAll(".nav-link").forEach(x=>x.classList.toggle("active",x.dataset.page===pg))}
function edit(){
  if(!me)return login();
  if(!term.active||$(".inline-edit"))return;
  $("[data-edit]").disabled=true;
  $(".article").innerHTML=`<section class="card editor"><h2>${parentRevision?"继续修改 #"+parentRevision.id:"申请修订"}<small>基于 v${term.version}</small></h2>
    ${parentRevision?`<p class="revision-hint">退回意见　${e(parentRevision.reviewer_note)}</p>`:""}
    ${F.map(([k,n])=>{
      const v=e(parentRevision?.changes?.[k]??term[k]);
      return `<label class="inline-edit">${n}${["name","english","aliases"].includes(k)?`<input name="${k}" value="${v}">`:`<textarea name="${k}" rows="5">${v}</textarea>`}</label>`
    }).join("")}
    <div class="edit-actions"><span>审定通过后更新正文</span><button class="btn" data-cancel>取消</button><button class="btn primary" data-preview>预览修订</button></div>
    <div id="preview"></div></section>`;
  $(".editor").scrollIntoView({block:"start"})
}
function changes(){
  const c={};
  for(const [k] of F){
    const value=$(".editor [name='"+k+"']").value.trim();
    if(value!==term[k])c[k]=value
  }
  return c
}
function preview(){
  const c=changes();
  if(!Object.keys(c).length)return toast("还没有修改内容");
  if(!(c.name??term.name))return toast("请填写中文正称");
  if(!(c.definition??term.definition))return toast("请补充定义");
  const reason=$("#reason")?.value??parentRevision?.reason??"";
  $("#preview").innerHTML=`<div class="revision-card preview-change" data-changes='${e(JSON.stringify(c))}'><h3>修订预览</h3>
    ${Object.entries(c).map(([k,v])=>`<div class="revision-field"><b>${F.find(x=>x[0]===k)[1]}</b><span class="old">${e(term[k]||"未填写")}</span><span class="new">${e(v||"清空此项")}</span></div>`).join("")}
    <label>修订理由与依据（至少 5 个字）<textarea id="reason" rows="3" maxlength="3000">${e(reason)}</textarea></label>
    <button class="btn primary" data-submitrev>${parentRevision?"重新提交审定":"提交修订申请"}</button></div>`;
  $("#preview").scrollIntoView({block:"nearest"})
}
async function clickHandler(ev){let x=ev.target.closest("button,a");
if(!ev.target.closest("#notices"))closeNotices();
if(x?.id==="notice-toggle"){
  $("#account-menu").hidden=true;
  if($("#toast a"))hideToast();
  if(!$("#notice-panel").hidden)return closeNotices();
  $("#notice-panel").hidden=false;
  x.setAttribute("aria-expanded","true");
  return loadNotices()
}
if(x?.matches("#notice-panel a,#toast a")){
  closeNotices();
  if(x.closest("#toast"))setTimeout(hideToast,0);
  if($(".inline-edit")||Array.from(document.querySelectorAll(".decision-note textarea")).some(el=>el.value.trim())){
    x.target="_blank";x.rel="noopener"
  }else{
    x.removeAttribute("target");
    if(x.hash===location.hash){ev.preventDefault();return route()}
  }
  return
}
if(x?.matches("[data-submitrev],[data-dec],[data-sendballot],[data-resolve],[data-loginsubmit],[data-regsubmit]")&&x.disabled)return;if(x?.id!=="account")$("#account-menu").hidden=true;
if(!x)return;
if(x.type==="submit"&&x.form){ev.preventDefault();if(!x.form.reportValidity())return}
const once=x.matches("[data-invite],[data-new-role],[data-submitrev],[data-dec],[data-sendballot],[data-resolve],[data-loginsubmit],[data-regsubmit]");
if(once)x.disabled=true;
try{
if(x.hasAttribute("data-discuss")){$("#discussion").scrollIntoView();return}
if(x.dataset.page){go(x.dataset.page);return}if(x.dataset.go){go(x.dataset.go);return}if(x.dataset.category){go("category/"+enc(x.dataset.category));return}if(x.dataset.matrixCategory){go("matrix/"+x.dataset.matrixCategory);return}if(x.dataset.group){go("group/"+x.dataset.group);return}if(x.dataset.term){go("term/"+x.dataset.term);return}if(x.dataset.history){go("history/"+x.dataset.history);return}
if(x.hasAttribute("data-invite")||x.dataset.newRole){
  const role=x.dataset.newRole||$("#invite-role").value;
  const result=await api("/admin/invites",{method:"POST",body:JSON.stringify({role})});
  if(!x.isConnected||me?.role!=="admin")return;
  showInvite(result,true);
  await inviteList();
  return
}
if(x.dataset.inviteFilter){await inviteList(x.dataset.inviteFilter);return}
if(x.hasAttribute("data-refresh-invites")||x.dataset.invitePage){
  const panel=$("#invite-list");
  await inviteList(panel.dataset.status,x.dataset.invitePage||panel.dataset.page);
  return
}
if(x.hasAttribute("data-copy-row")){
  const field=x.closest("tr").querySelector(".invite-value");
  try{await navigator.clipboard.writeText(field.textContent);toast("邀请码已复制")}
  catch{
    const range=document.createRange();
    range.selectNodeContents(field);
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    toast("已选中邀请码，请手动复制")
  }
  return
}
if(x.hasAttribute("data-copy-invite")){
  const field=$("#invite-code"),feedback=$("#invite-feedback");
  try{await navigator.clipboard.writeText(field.value);feedback.textContent="邀请码已复制"}
  catch{field.select();feedback.textContent="已选中邀请码，请手动复制。"}
  return
}
if(x.dataset.toggleUser){await api("/admin/users/"+x.dataset.toggleUser,{method:"PATCH",body:JSON.stringify({active:x.dataset.active!=="1"})});toast("账号已更新");return admin()}
if(x.dataset.admin!==undefined){go("admin");return}
if(x.id==="account"){let m=$("#account-menu");m.hidden=!m.hidden;m.innerHTML=me?' <button data-logout>退出登录</button>'+ (me.role==="admin"?'<button data-admin>账号与邀请管理</button>':''):'<button data-login>登录</button><button data-register>邀请码注册</button>';return}
if(x.dataset.login!==undefined){login();return}if(x.dataset.register!==undefined){register();return}if(x.dataset.close!==undefined){D.close();return}
if(x.dataset.loginsubmit!==undefined){me=(await api("/auth/login",{method:"POST",body:JSON.stringify(Object.fromEntries(new FormData($("#auth-form")).entries()))})).user;D.close();await refresh();return route()}
if(x.dataset.regsubmit!==undefined){
  const confirmation=$("#confirm-password");
  if(confirmation.value!==x.form.elements.password.value){
    confirmation.setAttribute("aria-invalid","true");
    toast("两次输入的密码不一致，请重新确认密码");
    confirmation.focus();
    return
  }
  await api("/auth/register",{method:"POST",body:JSON.stringify(Object.fromEntries(new FormData(x.form)))});
  toast("注册成功");return login()
}
if(x.dataset.logout!==undefined){await api("/auth/logout",{method:"POST",body:"{}"});await refresh();return route()}
if(x.dataset.edit!==undefined){parentRevision=null;return edit()}if(x.dataset.cancel!==undefined){parentRevision=null;return route()}if(x.dataset.preview!==undefined)return preview();
if(x.dataset.parent){if($(".inline-edit"))return toast("请先完成或取消当前修订");return go("term/"+x.dataset.entry+"?resume="+x.dataset.parent)}
if(x.dataset.submitrev!==undefined){let p=$(".preview-change"),reason=$("#reason").value.trim();if(JSON.stringify(changes())!==p.dataset.changes)return preview();if(reason.length<5)return toast("请填写修订理由");await api("/terms/"+term.id+"/revisions",{method:"POST",body:JSON.stringify({base_version:term.version,changes:JSON.parse(p.dataset.changes),reason,parent_revision_id:parentRevision?.id||null})});parentRevision=null;toast("申请已提交，参与者均可查看");await route();counts();$("#discussion")?.scrollIntoView();return}
if(x.hasAttribute("data-dec")){
  const form=x.closest(".review-form"),decision=form.querySelector("input:checked")?.value;
  const note=form.querySelector("textarea");
  if(!decision)return toast("请选择审定结果");
  if(note.value.trim().length<3){note.focus();return toast("请填写至少 3 个字的审定意见")}
  await api("/revisions/"+x.dataset.id+"/decision",{method:"POST",body:JSON.stringify({decision,note:note.value})});
  toast(reviewOptions[decision][3]);await route();counts();return
}
if(x.dataset.propose){if(!me)return login();modal("发起删除提议",'<p>提交后自动计入一票支持删除。</p><label>删除理由（至少 10 个字）<textarea id="why" rows="4"></textarea></label><button class="btn primary" data-sendballot="'+x.dataset.propose+'">提交提议</button>');return}
if(x.dataset.sendballot){if($("#why").value.trim().length<10)return toast("删除理由至少填写 10 个字");await api("/terms/"+x.dataset.sendballot+"/ballots",{method:"POST",body:JSON.stringify({reason:$("#why").value})});D.close();toast("提议已提交");await route();counts();return}
if(x.dataset.vote){let z=await api("/ballots/"+x.dataset.id+"/vote",{method:"POST",body:JSON.stringify({choice:x.dataset.vote})});toast("投票已记录。删除 "+z.remove_votes+" 票，保留 "+z.keep_votes+" 票");return route()}
if(x.dataset.resolve){let note=prompt("填写表决处理说明");if(note!==null){if(note.trim().length<3)return toast("处理说明至少填写 3 个字");await api("/ballots/"+x.dataset.id+"/resolve",{method:"POST",body:JSON.stringify({decision:x.dataset.resolve,note})});await route();counts();return}}
if(x.dataset.source!==undefined){$("#source-data").hidden=!$("#source-data").hidden;return}
if(x.dataset.p)return filterList(+x.dataset.p)
}catch(err){if(err.name!=="AbortError")toast(err.message)}finally{if(once&&x.isConnected)x.disabled=false}}
document.addEventListener("click",clickHandler);
document.addEventListener("submit",ev=>{
  if(ev.target.id==="auth-form"){ev.preventDefault();ev.target.querySelector("[type=submit]").click()}
});
document.addEventListener("input",ev=>{
  if(ev.target.closest(".inline-edit")&&$(".preview-change")){
    $("[data-submitrev]").disabled=true;
    $("[data-submitrev]").textContent="内容已更改，请重新预览"
  }
  if(ev.target.id==="q"&&!ev.isComposing){
    clearTimeout(window.qtimer);
    window.qtimer=setTimeout(()=>{if(ev.target.isConnected)filterList()},260)
  }
});
document.addEventListener("change",ev=>{
  if(["cat","st"].includes(ev.target.id))filterList();
  if(ev.target.matches(".review-options input")){
    const button=ev.target.closest(".review-form").querySelector("[data-dec]");
    button.textContent=reviewOptions[ev.target.value][2];
    button.className=ev.target.value==="reject"?"btn danger":"btn primary";
    button.disabled=false
  }
  if(["revision-status","revision-scope"].includes(ev.target.id))go("revisions?status="+$("#revision-status").value+($("#revision-scope").value==="mine"?"&mine=1":""))
});
document.addEventListener("keydown",ev=>{
  if((ev.ctrlKey||ev.metaKey)&&ev.key.toLowerCase()==="k"){ev.preventDefault();$("#search").focus()}
  if(ev.key==="Escape"){
    $("#account-menu").hidden=true;
    if(!$("#notice-panel").hidden){closeNotices();$("#notice-toggle").focus()}
  }
  if(ev.target.id==="search"&&ev.key==="Enter"&&!ev.isComposing)go("terms?q="+enc(ev.target.value))
});
$("#search").addEventListener("input",ev=>{
  clearTimeout(window.stimer);
  if(!ev.isComposing)window.stimer=setTimeout(()=>go("terms?q="+enc(ev.target.value)),500)
});
window.addEventListener("hashchange",()=>{window.scrollTo(0,0);route()});
async function init(){await refresh();await route()}
init();
