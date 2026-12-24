from pathlib import Path
p=Path('community/static/app.js')
s=p.read_text(encoding='utf8')
old='async function termPage(id,hist=false){term=await api("/terms/"+id);let h=await api("/terms/"+id+"/history"),revs='
new='async function termPage(id,hist=false){term=await api("/terms/"+id);if(hist&&!me){M.innerHTML="<section class=\\"card\\"><h2>版本历史</h2><p>登录后查看原表审定意见和共创记录。</p><button class=\\"btn primary\\" data-login>登录</button></section>";return}let h=me?await api("/terms/"+id+"/history"):{items:[]},revs='
assert old in s
s=s.replace(old,new)
s=s.replace('编写者 ${e(t.source.author||"未填写")}<br>原表审定者 ${e(t.source.reviewer||"未填写")}<br>','${me?`编写者 ${e(t.source.author||"未填写")}<br>原表审定者 ${e(t.source.reviewer||"未填写")}<br>`:""}')
p.write_text(s,encoding='utf8')
