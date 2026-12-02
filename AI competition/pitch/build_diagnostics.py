from pathlib import Path
import json,html,re,zipfile,copy
from lxml import etree as E
root=Path(__file__).resolve().parents[2]; out=root/'AI competition/pitch'
BG='F8F7F0'; INK='123744'; GREEN='006C60'; MINT='DCEFE7'; AMBER='DCEFE7'
order=[1,2,18,7,8,9,4,10,17,11,16,12,13,5,19,14,15]
loop_page=order.index(17)+1
pages=[]
def page(title,sub,foot,source):
 p={'title':title,'sub':sub,'foot':foot,'source':source,'els':[]};pages.append(p);return p
def node(p,x,y,w,h,text,kind='rect',llm=False):p['els'].append(('node',x,y,w,h,text,kind,llm))
def edge(p,x1,y1,x2,y2,label=''):
 assert x1==x2 or y1==y2
 p['els'].append(('edge',x1,y1,x2,y2,label))
def label(p,x,y,text):p['els'].append(('label',x,y,text))
p=page('問題解析與分析分流','確認分析目標，再依資料條件選擇方法。','LLM 負責理解與選擇；程式負責檢查資料條件、執行分析與保存證據。','設計參考：Hong et al. (2024), Data Interpreter；本案使用預先設定的分析方法。')
node(p,48,208,224,64,'LLM：拆解問題\n對象、目標與證據',llm=True)
node(p,368,200,224,80,'目標明確？','diamond');edge(p,272,240,368,240)
node(p,688,208,224,64,'詢問使用者\n回答後重新解析','roundRect');edge(p,592,240,688,240,'否')
node(p,368,316,224,64,'程式：鎖定方案\n版本、指標、基準');edge(p,480,280,480,316,'是')
node(p,48,416,224,48,'授課依據／權重變動\n→ 排名診斷')
node(p,368,416,224,48,'預測實際授課者\n→ 逐期預測診斷')
node(p,688,416,224,48,'教學品質：需要成效資料\n教師意願：查看問卷')
edge(p,400,380,400,392);edge(p,400,392,160,392);edge(p,160,392,160,416)
edge(p,480,380,480,416)
edge(p,560,380,560,392);edge(p,560,392,800,392);edge(p,800,392,800,416)
edge(p,912,240,936,240);edge(p,936,240,936,184);edge(p,936,184,160,184);edge(p,160,184,160,208)
label(p,360,158,'補充答案後，重新解析')
p['return_paths']=[(912,240)]
p=page('分析分支：解釋與檢查排名','先解釋排名，再檢查權重影響；各分支的結果皆交由補查迴圈核對。','候選人不超過三位時，改看第一名或完整名次分布，避免前三名指標失去意義。','方法：SMAA-2；診斷流程參考 Gabry et al. (2019)。')
node(p,48,176,224,80,'候選資料完整有效？','diamond')
node(p,368,184,224,64,'分項比較\n分數、差距、紀錄 ID');edge(p,272,216,368,216,'是')
node(p,672,176,216,80,'LLM：需查穩定性？','diamond',llm=True);edge(p,592,216,672,216)
node(p,48,292,224,64,'列出缺少的資料\n暫不判定排名','roundRect');edge(p,160,256,160,292,'否')
node(p,672,280,216,80,'權重敏感度／\n研究權重比較\n研究資料不全則略過該項');edge(p,780,256,780,280,'是')
node(p,368,280,224,80,'調整權重後\n第一名改變？','diamond');edge(p,672,320,592,320)
node(p,368,392,224,48,'說明各組權重的結果','roundRect');edge(p,480,360,480,392,'是')
node(p,48,392,224,48,'已測試權重下\n第一名不變','roundRect');edge(p,368,320,312,320,'否');edge(p,312,320,312,416);edge(p,312,416,272,416)
node(p,672,392,216,48,'保留分項比較結果','roundRect')
edge(p,888,216,912,216,'否');edge(p,912,216,912,416);edge(p,912,416,888,416)
node(p,256,472,448,32,f'結果與缺口交回補查迴圈（第 {loop_page} 頁）','roundRect')
edge(p,48,324,32,324);edge(p,32,324,32,456);edge(p,32,456,480,456);edge(p,480,456,480,472)
edge(p,160,440,160,456);edge(p,480,440,480,456);edge(p,780,440,780,456);edge(p,780,456,480,456)
p=page('分析分支：預測實際授課者','用歷史資料預測下一學期授課者，以最近同課授課者為比較基準。\n彙總含基準替代，分列模型成功與替代任務數。','模型設定在測試前固定；改善幅度與不確定性一起呈現。','依據：Cawley & Talbot (2010)；現行逐期回測已完成，新增診斷路由為設計。')
node(p,48,176,224,80,'① 資料早於測試期？','diamond')
node(p,368,184,224,64,'逐期重建特徵與模型\n固定指標、比較基準');edge(p,272,216,368,216,'是')
node(p,688,176,224,80,'② 模型可正常訓練？','diamond');edge(p,592,216,688,216)
node(p,48,300,224,64,'停止評估／修正時間劃分\n保留失敗紀錄','roundRect');edge(p,160,256,160,300,'否')
node(p,688,292,224,80,'記錄失敗學期\n按預定方案使用基準','roundRect');edge(p,800,256,800,292,'否');edge(p,688,332,592,332)
node(p,368,292,224,80,'命中率、任務數與基準差\n分組結果與不確定性');edge(p,744,236,744,280,'是');edge(p,744,280,480,280);edge(p,480,280,480,292)
node(p,368,400,224,64,'③ LLM 解讀分析結果\n與基準的差異及不確定性',llm=True);edge(p,480,372,480,400)
node(p,48,400,224,64,'提供預測機率前\n須另行檢查機率校準')
node(p,688,400,224,64,'英語班等分組結果\n樣本較少時，保留不確定性')
p['notes']=[[(368,348),(320,348),(320,432),(272,432)],[(592,348),(640,348),(640,432),(688,432)]]
node(p,256,480,448,28,f'結果與缺口交回補查迴圈（第 {loop_page} 頁）','roundRect')
edge(p,480,464,480,480)
edge(p,48,332,32,332);edge(p,32,332,32,494);edge(p,32,494,256,494)

p=page('補查迴圈：用新證據重新檢查結論','LLM 根據分析結果草擬結論，再由程式核對數值、來源與適用範圍。','補查有上限；資料不足或沒有進展時，交付已知結果與尚未回答的問題。','設計依據：Data Interpreter；數值與引用通過，不代表自由文字推論必然正確。')
node(p,64,200,224,64,'① LLM 草擬結論\n附證據 ID',llm=True)
node(p,376,192,224,80,'② 數值、引用與\n適用範圍通過？','diamond');edge(p,288,232,376,232)
node(p,704,200,208,64,'交付已核對結果\n附來源與適用範圍','roundRect');edge(p,600,232,704,232,'是')
node(p,376,352,224,80,'可補查且\n未達執行上限？','diamond');edge(p,488,272,488,352,'否')
node(p,64,360,224,64,'③ LLM 選可行補查\n程式執行、保存新證據',llm=True);edge(p,376,392,288,392,'是')
node(p,704,360,208,64,'退出\n已確認結果與待解問題','roundRect');edge(p,600,392,704,392,'否')
edge(p,176,360,176,264,'新增證據，再次檢查')
node(p,704,288,208,56,'超出規則的解釋\n另列待人工確認','roundRect');edge(p,808,264,808,288)
p['return_paths']=[(176,360)]
# Separate source, provider and storage trees: each leaf is one deployable option.
def text(p,x,y,w,h,t,size=18,fill=None,stroke=None):p['els'].append(('custom',x,y,w,h,t,size,fill,stroke))
p=page('跨校資料接入與部署選項','依校方欄位定義接入資料，並選擇模型供應商與儲存方式。','Blob／本機來源使用 CSV 或 JSON；各家端點、認證與校方部署須個別驗收。','ChatGPT、Claude 為辨識用產品名稱；程式透過模型 API 連接。')
p['status']='跨校架構　／　可替換後端';p['legend']=False
text(p,48,176,864,32,'確認欄位含義　→　建立欄位對照　→　驗證並保存',21)
for x,title,opts in [(48,'課表來源',['PostgreSQL','MySQL','Azure Blob','本機 CSV／JSON']),(352,'模型供應商',['Azure OpenAI','OpenAI（ChatGPT）','Anthropic（Claude）','校內部署模型']),(656,'分析資料儲存',['PostgreSQL','MySQL','Azure Blob Storage','本機目錄'])]:
 text(p,x,236,256,48,title,21,MINT,GREEN)
 for j,opt in enumerate(opts):
  y=308+j*48
  p['els'].append(('branch',[(x+52-j*12,284),(x+52-j*12, y+18),(x+72,y+18)]))
  text(p,x+72,y,184,36,opt,15,'FFFFFF','9BB4AF')
p=page('教師 A 領先 C，主要差距來自同一門課的授課經驗','示範課程 DEMO101：目前權重下的排名與授課紀錄。','同一門課的授課經驗分項差：29.00 − 14.67 = 14.33 分。','Power BI 讀取預先匯出的資料；紀錄用於授課人選評估，時段與意願仍待確認。')
p['status']='候選比較　／　人工建立的示範資料';p['legend']=False
text(p,48,180,864,32,'歷史總分：A 84.07　／　C 47.33',21)
text(p,48,222,480,32,'A 與 C 的加權分項差距（分）',22)
case=json.loads((root/'AI competition/public_demo/cases/DEMO101.json').read_text())
ca,cc=case['candidates'][:2]
for j,key in enumerate(['同課經驗','正式 EMI','相關課程','英語授課','新近性']):
 delta=round(ca['scores'][key]-cc['scores'][key],2);y=272+j*40
 text(p,48,y-4,120,28,key,18)
 text(p,176,y,delta*16,20,'',16,GREEN if j==0 else '789088')
 text(p,184+delta*16,y-4,72,28,f'{delta:.2f}',18)
text(p,560,222,352,36,'最大分項差距：同課經驗',22,MINT)
text(p,576,274,336,28,'A 29.00 − C 14.67 = 14.33 分',19)
text(p,560,324,352,32,'教師 A 的一筆授課紀錄',22)
for y,t in [(366,'資料結構基礎 · DEMO101'),(400,'114 學年度上學期 · 英語授課'),(434,'校方認定 EMI · PUBLIC-O0003')]:text(p,560,y,352,28,t,18)
p=page('歷史回測：三種方法的命中率','共 139 次預測，每次對應一門課在一學期的授課人選，涵蓋 17 學期、18 門課。\n前三名包含至少一位實際授課者，即算命中。','前三名含至少一位實際授課者即命中；五構面為 128／139 次。','第一名命中率與基準的差異區間包含零，目前尚無明確改善證據。')
p['status']='既有統計方法回測　／　實際授權資料，未納入 LLM 迴圈';p['legend']=False
text(p,48,188,864,48,'',18,MINT)
for x,w,t in [(64,352,'方法'),(440,224,'第一名命中'),(696,192,'前三名命中')]:text(p,x,196,w,32,t,21)
for i,(a,b,c) in enumerate([('最近同課授課者（基準）','83.45%','89.93%'),('五項授課指標加權','80.58%','92.09%'),('邏輯迴歸','84.89%','92.09%')]):
 y=256+i*68
 text(p,48,y+48,864,1,'',12,'CAD8D1')
 for x,w,t in [(64,352,a),(440,224,b),(696,192,c)]:text(p,x,y,w,36,t,24)
text(p,48,452,864,24,'第一名命中率與基準的差異區間包含零，目前尚無明確改善證據。',17)
text(p,48,480,864,24,'此回測衡量實際授課者預測；行政節時與理由品質另由試辦驗證。',17)
p=page('以統計證據檢驗 LLM 的判斷','排名由多項授課紀錄加權計算；調整權重後，需要重新檢查結果。\n例如：降低同一門課授課經驗的權重，目前排名較高的教師還會領先嗎？','優勢：判斷可以被證據修正；是否更準確，仍須以相同任務做對照實驗。','流程比較，限定未接統計驗證的 Agent；本例敏感度結果尚未計算，完整流程尚未整合至系統。')
p['status']='方案優勢　／　流程示意，完整迴圈尚未整合';p['legend']=False
text(p,48,184,384,32,'未加入統計檢查的 LLM 流程',22)
text(p,528,184,384,32,'本案：LLM 判斷＋統計檢查',22)
node(p,48,232,352,56,'讀取分數與授課摘要')
node(p,48,334,352,56,'LLM 推估權重改變的影響',llm=True)
node(p,48,436,352,56,'輸出理由\n未以不同權重重新計算','roundRect')
edge(p,224,288,224,334);edge(p,224,390,224,436)
node(p,528,232,384,56,'統計工具計算分項差\n找出排名差異的主要因素')
node(p,528,300,384,56,'LLM 提出待驗證判斷\n這項授課經驗的權重可能影響排名',llm=True)
node(p,528,368,384,56,'程式執行權重敏感度分析\n依預先設定的多組權重重新排序')
node(p,528,436,384,56,'依重排結果說明適用情境\n資料不足：暫不下結論、列出缺口','roundRect')
edge(p,720,288,720,300);edge(p,720,356,720,368);edge(p,720,424,720,436)
p=page('方法與驗證紀錄','分析方法的適用條件與測試範圍。','程式與論文索引：AI competition/AGENT_API_ARCHITECTURE.md','版本基礎：eb8ddbf；回測方法：evaluation/rolling_teacher_backtest/README.md。')
p['status']='技術附件';p['legend']=False
text(p,48,172,864,32,'驗證範圍',22)
text(p,48,212,864,28,'27 項後端、4 項資料接入與模型協定測試通過；SQL 用 SQLite 實測。',18)
text(p,48,242,864,28,'Blob 與模型端點採模擬測試；實際校方資料庫、供應商端點仍待驗收。',18)
text(p,48,290,864,32,'統計條件',22)
text(p,48,330,864,28,'訓練須具兩類標記且正常收斂；回測區間按課號分組重抽樣。',18)
text(p,48,360,864,28,'調參限訓練期；預測機率須另行檢查校準。',18)
text(p,48,408,864,32,'迴圈上限（設計值，待校準）',22)
text(p,48,448,864,24,'最多 8 次規劃、120 秒；連續 2 輪無進展則交付已知結果與缺口。',17)
p=page('分析紀錄與人工覆核','保存資料接入後的分析紀錄，供人員查閱方法、統計結果與停止原因。','系統另記錄資料與方法版本、統計證據編號及覆核意見；結論仍須通過證據檢查。','功能參考：LangGraph Persistence、LangSmith Observability、Langfuse Observability；尚未串接。')
p['status']='後續規劃';p['legend']=False
text(p,48,180,432,32,'紀錄內容',22)
node(p,48,232,416,56,'方法選擇與理由摘要\n問題、分支、模型與資料版本')
node(p,48,324,416,56,'工具執行與統計證據\n參數、結果、證據 ID、錯誤')
node(p,48,416,416,48,'結論與覆核紀錄\n停止原因、審查人與意見','roundRect')
edge(p,256,288,256,324);edge(p,256,380,256,416)
text(p,544,180,368,32,'可用工具',22)
text(p,544,244,368,32,'LangGraph：狀態保存與恢復',20)
text(p,544,328,368,28,'LangSmith／Langfuse',20)
text(p,544,360,368,28,'模型與工具呼叫追蹤',18)
text(p,544,428,368,32,'本案：證據核對與人工覆核',20)
# Merge the administrative problem and the delivered support in one comparison.
p=page('行政需求與助理提供的支援','輸入：指定課程與校方授權的歷史開課資料。','','')
p['status']='方案說明';p['legend']=False
text(p,48,184,336,32,'行政需求',22)
text(p,480,184,432,32,'助理提供的支援',22)
for y,left,right,detail in [
 (244,'資料分散','整合授課紀錄','集中查找課程與教師的歷史授課資料'),
 (324,'比較費時','提供排名與分項差距','比較授課依據，連結原始紀錄'),
 (404,'名單仍須確認','列出待核對事項','任教資格、授課負荷、時段與意願由承辦人確認')]:
 text(p,48,y,304,32,left,22)
 edge(p,352,y+16,448,y+16)
 text(p,480,y-2,432,32,right,22)
 text(p,480,y+32,432,28,detail,17)
# Shared drawing commands yield SVG and native PowerPoint shapes.
NS={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def q(n):a,b=n.split(':');return '{'+NS[a]+'}'+b
def sub(e,n,**attrs):return E.SubElement(e,q(n),{k:str(v) for k,v in attrs.items()})
def render(p,index,base):
 tree=E.fromstring(base);sp=tree.find('.//p:spTree',NS)
 for v in list(sp)[2:]:sp.remove(v)
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" role="img" aria-labelledby="diagnostics-{index}-title diagnostics-{index}-desc"><title id="diagnostics-{index}-title">{p["title"]}</title><desc id="diagnostics-{index}-desc">{p["sub"]}</desc><rect width="960" height="540" fill="#{BG}"/>']
 counter=2
 def shape(x,y,w,h,text='',geom='rect',fill=None,size=18,stroke=None,bold=False):
  nonlocal counter
  counter+=1;z=sub(sp,'p:sp');nv=sub(z,'p:nvSpPr');sub(nv,'p:cNvPr',id=counter,name='Diagnostic '+str(counter));sub(nv,'p:cNvSpPr');sub(nv,'p:nvPr');pr=sub(z,'p:spPr');tr=sub(pr,'a:xfrm');sub(tr,'a:off',x=round(x*12700),y=round(y*12700));sub(tr,'a:ext',cx=round(w*12700),cy=round(h*12700));sub(sub(pr,'a:prstGeom',prst=geom),'a:avLst')
  if fill:sub(sub(pr,'a:solidFill'),'a:srgbClr',val=fill)
  else:sub(pr,'a:noFill')
  ln=sub(pr,'a:ln',w=12700)
  if stroke:sub(sub(ln,'a:solidFill'),'a:srgbClr',val=stroke)
  else:sub(ln,'a:noFill')
  if text:
   tb=sub(z,'p:txBody');sub(tb,'a:bodyPr',anchor='ctr',lIns=0,rIns=0,tIns=0,bIns=0);sub(tb,'a:lstStyle')
   for line in text.split('\n'):
    pp=sub(tb,'a:p');sub(pp,'a:pPr',algn='ctr' if fill else 'l');rr=sub(pp,'a:r');rp=sub(rr,'a:rPr',lang='zh-TW',sz=size*100,b='1' if bold else '0');sub(sub(rp,'a:solidFill'),'a:srgbClr',val=INK);sub(rp,'a:latin',typeface='Noto Sans CJK TC');sub(rp,'a:ea',typeface='Noto Sans CJK TC');sub(rr,'a:t').text=line
  if fill:
   if geom=='diamond':svg.append(f'<polygon points="{x+w/2},{y} {x+w},{y+h/2} {x+w/2},{y+h} {x},{y+h/2}" fill="#{fill}" stroke="#{stroke or fill}"/>')
   else:svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{24 if geom=="roundRect" else 0}" fill="#{fill}" stroke="#{stroke or fill}"/>')
  ss=text.split('\n')
  for j,line in enumerate(ss):
   yy=y+h/2-(len(ss)-1)*size*.65+j*size*1.3
   svg.append(f'<text x="{x+w/2 if fill else x}" y="{yy}" dominant-baseline="central" text-anchor="{"middle" if fill else "start"}" font-size="{size}" font-weight="{700 if bold else 400}" fill="#{INK}" font-family="Noto Sans CJK TC,sans-serif">{html.escape(line)}</text>')
 shape(0,0,960,540,fill=BG)
 shape(48,102,540,24,p.get('status','診斷流程設計　／　尚未整合至系統'),size=14)
 if p.get('legend',True):
  shape(636,108,14,14,fill=AMBER,stroke=GREEN);shape(658,104,100,20,'LLM 參與',size=13)
  shape(768,108,14,14,fill='FFFFFF',stroke='789088');shape(790,104,130,20,'程式／任務狀態',size=13)
 shape(48,48,864,48,p['title'],size=30,bold=True)
 shape(48,136,864,28,p['sub'],size=17)
 # Join consecutive segments into one route; arrowheads occur only at targets.
 routes=[]
 for el in p['els']:
  if el[0]!='edge':continue
  _,x1,y1,x2,y2,lab=el
  if routes and routes[-1][-1]==(x1,y1) and not lab:routes[-1].append((x2,y2))
  else:routes.append([(x1,y1),(x2,y2)])
 for el in p['els']:
  if el[0]=='branch':routes.append(el[1])
 for pts in routes:
  is_return=pts[0] in p.get('return_paths',[])
  route_color=GREEN if is_return else '789088'
  path=f'M {pts[0][0]} {pts[0][1]}'
  for i in range(1,len(pts)-1):
   ax,ay=pts[i-1];x,y=pts[i];bx,by=pts[i+1]
   radius=min(8,abs(x-ax)+abs(y-ay),abs(bx-x)+abs(by-y))/2 if min(abs(x-ax)+abs(y-ay),abs(bx-x)+abs(by-y))<16 else 8
   before=(x+(ax-x)/max(abs(ax-x)+abs(ay-y),1)*radius,y+(ay-y)/max(abs(ax-x)+abs(ay-y),1)*radius)
   after=(x+(bx-x)/max(abs(bx-x)+abs(by-y),1)*radius,y+(by-y)/max(abs(bx-x)+abs(by-y),1)*radius)
   path+=f' L {before[0]} {before[1]} Q {x} {y} {after[0]} {after[1]}'
  path+=f' L {pts[-1][0]} {pts[-1][1]}'
  svg.append(f'<path d="{path}" fill="none" stroke="#{route_color}" stroke-width="{3 if is_return else 1.6}"/>')
  # Native editable PowerPoint line segments.
  for (x1,y1),(x2,y2) in zip(pts,pts[1:]):
   count=len(svg);shape(min(x1,x2),min(y1,y2),max(abs(x2-x1),3 if is_return else 1),max(abs(y2-y1),3 if is_return else 1),fill=route_color);del svg[count:]
  x1,y1=pts[-2];x2,y2=pts[-1]
  count=len(svg);shape(x2-3,y2-3,6,6,geom='triangle',fill=route_color);del svg[count:]
  sp[-1].find('p:spPr/a:xfrm',NS).set('rot',str((90 if x2>x1 else 270 if x2<x1 else 180 if y2>y1 else 0)*60000))
  svg.append(f'<path d="M {x2} {y2} l {-6 if x2>x1 else 6 if x2<x1 else -3} {-3 if y1==y2 else -6 if y2>y1 else 6} l {0 if y1==y2 else 6} {6 if y1==y2 else 0} Z" fill="#{route_color}"/>')
 for pts in p.get('notes',[]):
  svg.append('<path d="'+ 'M '+ ' L '.join(f'{x} {y}' for x,y in pts)+'" fill="none" stroke="#9BB4AF" stroke-width="1" stroke-dasharray="4 4"/>')
  for (x1,y1),(x2,y2) in zip(pts,pts[1:]):
   count=len(svg);shape(min(x1,x2),min(y1,y2),max(abs(x2-x1),1),max(abs(y2-y1),1),fill='9BB4AF');del svg[count:]
 for el in p['els']:
  if el[0]=='node':
   _,x,y,w,h,t,k,llm=el;shape(x,y,w,h,t,k,AMBER if llm else 'FFFFFF',17,GREEN if llm or k=='diamond' else '789088')
  elif el[0]=='custom':
   _,x,y,w,h,t,n,f,st=el;shape(x,y,w,h,t,fill=f,size=n,stroke=st,bold=(n==22))
  elif el[0]=='label':_,x,y,t=el;shape(x,y,min(560,912-x),24,t,size=15)
  elif el[0]=='edge' and el[-1]:
   _,x1,y1,x2,y2,t=el;shape((x1+x2)/2+8 if x1==x2 else (x1+x2)/2-len(t)*7, (y1+y2)/2-24 if y1==y2 else (y1+y2)/2-10,len(t)*14+4,20,t,fill=BG,size=13)
 shape(900,508,32,20,str(index),size=12)
 svg.append('</svg>')
 return E.tostring(tree,xml_declaration=True,encoding='UTF-8',standalone=True),''.join(svg)
with zipfile.ZipFile(out/'campus.pptx') as z:files={n:z.read(n) for n in z.namelist()}
page_ids=[10,11,16,17,5,7,12,18,15,19,2]
prior_pres=E.fromstring(files['ppt/presentation.xml'])
prior_rels={e.get('Id'):e.get('Target') for e in E.fromstring(files['ppt/_rels/presentation.xml.rels'])}
prior_order=[int(re.search(r'slide(\d+)\.xml',prior_rels[e.get(q('r:id'))])[1]) for e in prior_pres.find('p:sldIdLst',NS)]
svgs=[]
for i,p in enumerate(pages):
 n=page_ids[i];xml,svg=render(p,order.index(n)+1,files['ppt/slides/slide10.xml']);files[f'ppt/slides/slide{n}.xml']=xml;svgs.append(svg)
 (out/f'diagnostic-{i+1}.svg').write_text(svg)
pres=E.fromstring(files['ppt/presentation.xml']);ids=pres.find('p:sldIdLst',NS);rels=E.fromstring(files['ppt/_rels/presentation.xml.rels']);ct=E.fromstring(files['[Content_Types].xml'])
# Remove the two merged pages from the package as well as the slide order.
for n in (3,6):
 files.pop(f'ppt/slides/slide{n}.xml',None)
 files.pop(f'ppt/slides/_rels/slide{n}.xml.rels',None)
for rel in list(rels):
 if rel.get('Target') in ('slides/slide3.xml','slides/slide6.xml'):
  rid=rel.get('Id')
  for el in list(ids):
   if el.get(q('r:id'))==rid:ids.remove(el)
  rels.remove(rel)
for el in list(ct):
 if el.get('PartName') in ('/ppt/slides/slide3.xml','/ppt/slides/slide6.xml'):ct.remove(el)
if 'docProps/app.xml' in files:
 app=E.fromstring(files['docProps/app.xml'])
 for el in app.iter():
  if E.QName(el).localname=='Slides':el.text=str(len(order))
 files['docProps/app.xml']=E.tostring(app)
rel_targets={e.get('Id'):e.get('Target') for e in rels}
slide_ids={int(re.search(r'slide(\d+)\.xml',rel_targets[e.get(q('r:id'))])[1]):e for e in ids}
for el in list(ids):ids.remove(el)
for n in order:ids.append(slide_ids[n])
for index,n in enumerate(order,1):
 t=E.fromstring(files[f'ppt/slides/slide{n}.xml'])
 for sp in t.findall('.//p:sp',NS):
  off=sp.find('p:spPr/a:xfrm/a:off',NS)
  if off is not None and n not in page_ids:
   xx=int(off.get('x'));yy=int(off.get('y'));runs=sp.findall('.//a:rPr',NS)
   if xx==46*12700:off.set('x',str(48*12700))
   if yy==76*12700:
    off.set('y',str(48*12700))
    for rp in runs:rp.set('sz','3000');rp.set('b','1')
   if yy==29*12700:
    off.set('y',str(102*12700))
    for rp in runs:rp.set('sz','1400');rp.set('b','0')
   if yy in [164*12700,266*12700,368*12700]:
    off.set('y',str(yy+12*12700))
    for rp in runs:rp.set('sz','2200')
   if yy in [207*12700,309*12700,411*12700,442*12700]:off.set('y',str(yy+12*12700))
   if xx in [883*12700,900*12700] and yy>=500*12700:
    off.set('x',str(900*12700));off.set('y',str(508*12700))
    for rp in runs:rp.set('sz','1200')
    tx=sp.find('.//a:t',NS)
    if tx is not None:tx.text=str(index)
 files[f'ppt/slides/slide{n}.xml']=E.tostring(t,xml_declaration=True,encoding='UTF-8',standalone=True)
files['ppt/presentation.xml']=E.tostring(pres);files['ppt/_rels/presentation.xml.rels']=E.tostring(rels);files['[Content_Types].xml']=E.tostring(ct)
with zipfile.ZipFile(out/'campus.pptx','w',zipfile.ZIP_DEFLATED) as z:
 for n,b in files.items():z.writestr(n,b)
parts=(out/'campus.typ').read_text().split('#pagebreak()')
parts_by_id=dict(zip(prior_order,parts));parts=[parts_by_id.get(n,'') for n in order]
for i,n in enumerate(page_ids):parts[order.index(n)]=f'\n#image("diagnostic-{i+1}.svg",width:960pt,height:540pt)\n'
for i in range(len(parts)):
 if order[i] not in page_ids:
  parts[i]=parts[i].replace('dx:46pt','dx:48pt').replace('dy:51pt, text(size:30pt','dy:63pt, text(size:30pt')
  parts[i]=re.sub(r'(dy:105pt, text\(size:14pt,fill:rgb\("#006C60"\),weight:)"bold"',r'\1"regular"',parts[i])
  parts[i]=parts[i].replace('dy:79pt, text(size:33pt','dy:63pt, text(size:30pt')
  parts[i]=parts[i].replace('dy:32pt, text(size:16pt','dy:105pt, text(size:14pt')
  for old in [167,269,371]:parts[i]=parts[i].replace(f'dy:{old}pt, text(size:25pt',f'dy:{old+12}pt, text(size:22pt')
  for old in [210,312,414,445]:parts[i]=parts[i].replace(f'dy:{old}pt, text(size:20pt',f'dy:{old+12}pt, text(size:20pt')
  parts[i]=re.sub(r'dx:(?:883|900)pt, dy:(?:506|511)pt, text\(size:(?:13|12)pt,fill:rgb\("#49626A"\),weight:"regular","\d+"',f'dx:900pt, dy:511pt, text(size:12pt,fill:rgb("#49626A"),weight:"regular","{i+1}"',parts[i])
 parts[i]=re.sub(r'(dx:883pt, dy:506pt, text\(size:13pt,fill:rgb\("#49626A"\),weight:"regular",)"\d+"',lambda m:m[1]+json.dumps(str(i+1)),parts[i])
(out/'campus.typ').write_text('#pagebreak()'.join(parts))
(out/'agent-diagnostics.html').write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><title>報告圖表</title><style>body{margin:0;background:#e5e6df}main{max-width:1040px;margin:auto}section{overflow-x:auto;margin:24px 0}svg{display:block;min-width:960px;width:100%}</style><body><main>'+''.join('<section>'+svgs[i]+'</section>' for i in [10,7,5,0,3,1,2,6,4,9,8])+'</main></body></html>')
print(f'Updated {len(order)}-slide report with reviewable trace design.')
