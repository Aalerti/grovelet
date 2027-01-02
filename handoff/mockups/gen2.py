import os,json
from gen import *
os.chdir('project')
NONE='renderVals() { return {}; }'
def P(w,h): return '{"$preview":{"width":%d,"height":%d}}'%(w,h)
# week
week=f'''<div class="g" style="{ROOT}; min-height: 800px; padding: 28px clamp(20px, 5vw, 64px) 40px; display: flex; flex-direction: column; gap: 36px">
{nav("Неделя")}<main style="width: 100%; max-width: 1152px; margin: 0 auto; display: flex; flex-direction: column; gap: 24px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 24px">
<h1 style="margin: 0; font-size: 28px; line-height: 1.2; font-weight: 600; letter-spacing: -0.01em">11–17 января</h1>
<div style="display: flex; gap: 20px">
<button type="button" style="font: inherit; color: var(--dim); background: none; border: 0; padding: 0; min-height: 44px; cursor: pointer">Раньше</button>
<button type="button" style="font: inherit; color: var(--dim); background: none; border: 0; padding: 0; min-height: 44px; cursor: pointer">Позже</button>
</div>
</div>
<div style="overflow-x: auto">
<div style="min-width: 900px; display: grid; grid-template-columns: 40px repeat(7, minmax(0, 1fr)); gap: 12px 10px">
<span></span>
<sc-for list="{{{{days}}}}" as="day" hint-placeholder-count="7">
<div style="font-size: 15px; color: {{{{day.color}}}}; font-weight: {{{{day.weight}}}}">{{{{day.name}}}}</div>
</sc-for>
<div style="position: relative; height: 574px; font-size: 14px; color: var(--dim); font-variant-numeric: tabular-nums">
<sc-for list="{{{{hours}}}}" as="hour" hint-placeholder-count="5">
<span style="position: absolute; left: 0; top: {{{{hour.top}}}}; line-height: 1">{{{{hour.label}}}}</span>
</sc-for>
</div>
<sc-for list="{{{{days}}}}" as="day" hint-placeholder-count="7">
<div style="position: relative; height: 574px">
<sc-for list="{{{{day.items}}}}" as="item" hint-placeholder-count="2">
<div style="position: absolute; left: 0; right: 0; top: {{{{item.top}}}}; height: {{{{item.height}}}}; box-sizing: border-box; padding: {{{{item.pad}}}}; border-radius: 6px; background: {{{{item.fill}}}}; color: {{{{item.color}}}}; font-size: 14px; line-height: 1.3; overflow-wrap: anywhere">{{{{item.title}}}}</div>
</sc-for>
<sc-if value="{{{{day.now}}}}" hint-placeholder-val="{{{{false}}}}">
<div role="img" aria-label="Сейчас 12:40" style="position: absolute; left: 0; right: 0; top: {{{{nowTop}}}}; height: 2px; background: var(--signal)"></div>
</sc-if>
</div>
</sc-for>
</div>
</div>
</main>
</div>'''
logic='''renderVals() {
const H = 41, y = (t) => (t - 8) * H;
const week = [
['Пн 11', [[10, 1.5, 'Алгоритмы'], [18, 1, 'Английский']]],
['Вт 12', [[9, 1.5, 'Лекция: базы данных'], [11, 1, 'Созвон по курсовой'], [15, 1, 'Стоматолог'], [18, 0, 'Позвонить маме'], [19, 1, 'Тренировка']]],
['Ср 13', [[10, 1.5, 'Практика: ОС'], [14, 0, 'Отдать книги']]],
['Чт 14', [[9, 1.5, 'Лекция: базы данных'], [18, 1, 'Английский']]],
['Пт 15', [[12, 1, 'Руководитель'], [18, 2.5, 'Кино с Аней']]],
['Сб 16', [[11, 1, 'Тренировка']]],
['Вс 17', [[20, 0, 'Обзор недели']]]
];
const now = 12 + 40 / 60;
return {
nowTop: y(now) + 'px',
hours: [9, 12, 15, 18, 21].map((h) => ({ label: String(h).padStart(2, '0') + ':00', top: y(h) + 'px' })),
days: week.map(([name, items], i) => ({
name, now: i === 1,
color: i === 1 ? 'var(--signal)' : i < 1 ? 'var(--dim)' : 'var(--ink)',
weight: i === 1 ? '600' : '400',
items: items.map(([t, len, title]) => {
const past = i < 1 || (i === 1 && t + len < now);
return { title, top: y(t) + 'px', height: len ? len * H - 3 + 'px' : 'auto', pad: len ? '3px 8px' : '0 8px',
fill: len && !past ? 'var(--block)' : 'transparent', color: past || !len ? 'var(--dim)' : 'var(--ink)' };
})
}))
};
}'''
page('Week','Неделя',week,P(1280,800),logic)
# note
def leaf(t,ind,on=False):
    return f'<li><a href="Note.dc.html"{" aria-current=page".replace("page",chr(34)+"page"+chr(34)) if on else ""} style="display: block; padding: 6px 0 6px {ind}px; color: {"var(--ink)" if on else "var(--dim)"}{"; font-weight: 600" if on else ""}">{t}</a></li>\n'
def folder(t,ind,open_):
    d='M2 4l4 4 4-4' if open_ else 'M4 2l4 4-4 4'
    return f'<li><button type="button" aria-expanded="{"true" if open_ else "false"}" style="font: inherit; color: var(--ink); background: none; border: 0; padding: 6px 0 6px {ind}px; display: flex; align-items: center; gap: 8px; cursor: pointer; text-align: left"><svg aria-hidden="true" width="12" height="12" viewBox="0 0 12 12" style="fill: none; stroke: var(--dim); stroke-width: 1.5"><path d="{d}"></path></svg>{t}</button></li>\n'
LINK='color: var(--ink); text-decoration: underline; text-decoration-color: var(--dim); text-underline-offset: 3px'
H2='margin: 12px 0 0; font-size: 20px; line-height: 1.3; font-weight: 600'
ART=f'''<p style="margin: 0">Тема: как выбор индекса в PostgreSQL влияет на скорость поиска по тексту. Сравниваю два вида, остальные только упоминаю.</p>
<h2 style="{H2}">Что измеряю</h2>
<ul style="margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px">
<li>Время запроса на 10 тысячах и на миллионе строк</li>
<li>Размер индекса на диске</li>
<li>Цена вставки новой строки</li>
</ul>
<h2 style="{H2}">Что прочитать</h2>
<p style="margin: 0">Начать с <a href="#" style="{LINK}">Как устроено B-дерево</a>, потом <a href="#" style="{LINK}">GIN и полнотекстовый поиск</a>.</p>
<p style="margin: 0; color: var(--dim)">#учёба #postgresql</p>'''
RAW='''# План курсовой

Тема: как выбор индекса в PostgreSQL влияет на скорость поиска по тексту. Сравниваю два вида, остальные только упоминаю.

## Что измеряю

- Время запроса на 10 тысячах и на миллионе строк
- Размер индекса на диске
- Цена вставки новой строки

## Что прочитать

Начать с [[Как устроено B-дерево]], потом [[GIN и полнотекстовый поиск]].

#учёба #postgresql'''
note=f'''<div class="g" style="{ROOT}; min-height: 800px; padding: 28px clamp(20px, 5vw, 64px) 40px; display: flex; flex-direction: column; gap: 48px">
{nav("Заметки")}<div style="flex: 1; display: flex; flex-wrap: wrap; gap: 40px 56px; width: 100%; max-width: 1152px; margin: 0 auto">
<nav aria-label="Папки" style="flex: 1 1 290px; max-width: 290px; display: flex; flex-direction: column; justify-content: space-between; gap: 32px">
<ul style="{UL}; font-size: 15px">
{folder("Учёба",0,True)}{folder("Курсовая",20,True)}{leaf("План курсовой",60,True)}{leaf("Как устроено B-дерево",60)}{leaf("GIN и полнотекстовый поиск",60)}{folder("Конспекты",20,False)}{folder("Проекты",0,False)}{folder("Книги",0,False)}{folder("По дням",0,False)}{leaf("Список покупок",20)}</ul>
<p role="status" style="margin: 0; font-size: 14px; color: var(--dim)">Нет сети. 2 правки отправятся сами.</p>
</nav>
<main style="flex: 999 1 460px; min-width: 0">
<div style="max-width: 660px; display: flex; flex-direction: column; gap: 16px">
<sc-if value="{{{{reading}}}}" hint-placeholder-val="{{{{true}}}}">
<article style="display: flex; flex-direction: column; gap: 16px; font-size: 17px; line-height: 1.6">
<div style="display: flex; justify-content: space-between; align-items: center; gap: 24px">
<h1 style="margin: 0; font-size: 34px; line-height: 1.15; font-weight: 600; letter-spacing: -0.02em">План курсовой</h1>
<button type="button" onClick="{{{{toggle}}}}" style="font: inherit; font-size: 16px; color: var(--dim); background: none; border: 0; padding: 0; min-height: 44px; cursor: pointer">Править</button>
</div>
{ART}
</article>
<section style="margin-top: 32px; padding-top: 20px; border-top: 1px solid var(--line)">
<h2 style="margin: 0 0 8px; font-size: 15px; font-weight: 400; color: var(--dim)">Сюда ссылаются</h2>
<p style="margin: 0; display: flex; flex-wrap: wrap; gap: 4px 24px"><a href="Main.dc.html" style="{LINK}">12 января</a><a href="#" style="{LINK}">Встреча с руководителем</a></p>
</section>
</sc-if>
<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{false}}}}">
<div style="display: flex; justify-content: space-between; align-items: center; gap: 24px">
<label for="raw" style="color: var(--dim); font-size: 15px">План курсовой.md</label>
<button type="button" onClick="{{{{toggle}}}}" style="font: inherit; color: var(--ink); font-weight: 600; background: none; border: 0; padding: 0; min-height: 44px; cursor: pointer">Готово</button>
</div>
<textarea id="raw" defaultValue="{{{{raw}}}}" style="width: 100%; box-sizing: border-box; height: 540px; font: inherit; font-size: 17px; line-height: 1.6; color: var(--ink); background: none; border: 0; padding: 0; resize: none; outline-offset: 12px; outline-color: var(--line)"></textarea>
</sc-if>
</div>
</main>
</div>
</div>'''
page('Note','Заметка',note,'{"editing":{"editor":"boolean","default":false},"$preview":{"width":1280,"height":800}}',
'''constructor(props) { super(props); this.state = { editing: null }; }
renderVals() {
const editing = this.state.editing ?? this.props.editing ?? false;
return { editing, reading: !editing, raw: %s, toggle: () => this.setState({ editing: !editing }) };
}'''%json.dumps(RAW,ensure_ascii=False))
page('NoteEdit','Заметка: правка','<div style="font-family: system-ui; color: #16171a; width: 100%">\n<dc-import name="Note" editing="{{true}}" hint-size="100%,800px"></dc-import>\n</div>',P(1280,800),NONE)
page('Dark','Сегодня ночью','<div style="font-family: system-ui; color: #f1f1ef; background: #141517; width: 100%">\n<dc-import name="Main" dark="{{true}}" hint-size="100%,800px"></dc-import>\n</div>',P(1280,800),NONE)
# palette
KEY='font-size: 14px; color: var(--dim); border: 1px solid var(--line); border-radius: 6px; padding: 2px 8px; white-space: nowrap'
def panel(value,inner,shadow=True,label="Найти или добавить"):
    sh='; box-shadow: 0 24px 64px rgba(22, 23, 26, 0.18)' if shadow else ''
    return f'''<div role="dialog" aria-label="{label}" style="background: var(--bg); border: 1px solid var(--line); border-radius: 14px{sh}; overflow: hidden">
<input aria-label="{label}" defaultValue="{value}" style="display: block; width: 100%; box-sizing: border-box; font: inherit; font-size: 22px; color: var(--ink); background: none; border: 0; padding: 22px 26px; outline: none">
<div style="border-top: 1px solid var(--line); padding: 10px">
{inner}</div>
</div>'''
def opt(a,b,k,on=False):
    return f'<button type="button" style="font: inherit; text-align: left; width: 100%; box-sizing: border-box; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px; align-items: center; padding: 12px 16px; border: 0; border-radius: 8px; cursor: pointer; color: var(--ink); background: {"var(--tint)" if on else "none"}"><span><span style="display: block{"; font-weight: 600" if on else ""}">{a}</span><span style="display: block; font-size: 15px; color: {"var(--ink)" if on else "var(--dim)"}">{b}</span></span>{f"<span style={chr(34)}{KEY}{chr(34)}>{k}</span>" if k else ""}</button>\n'
pal=f'''<div class="g" style="{ROOT}; position: relative; width: 1280px; height: 800px; overflow: hidden">
<div inert="" aria-hidden="true" style="position: absolute; inset: 0; opacity: 0.28"><dc-import name="Main" hint-size="1280px,800px"></dc-import></div>
<div style="position: absolute; left: 320px; top: 170px; width: 640px">
{panel("в пятницу в 18 кино с Аней",opt("кино с Аней","Событие, пятница, 15 января, 18:00","Enter",True)+opt("Искать в заметках","«в пятницу в 18 кино с Аней»",""))}
</div>
<a href="Main.dc.html" style="position: absolute; left: 320px; top: 410px; color: var(--dim); font-size: 15px; min-height: 44px; display: flex; align-items: center">Закрыть, Esc</a>
</div>'''
page('Palette','Ctrl K: понятная фраза',pal,P(1280,800),NONE)
def small(name,title,h,value,inner,label):
    page(name,title,f'<div class="g" style="{ROOT}; width: 640px; height: {h}px; padding: 24px; background: #e4e4e1">\n{panel(value,inner,True,label)}\n</div>',P(640,h),NONE)
small('Ask','Глобальный хоткей: нет времени',300,"завтра купить билеты",
 '<p style="margin: 0; padding: 12px 16px 4px">Завтра, 13 января, в <label for="t" style="position: absolute; width: 1px; height: 1px; overflow: hidden">Время</label><input id="t" defaultValue="09:00" style="font: inherit; font-weight: 600; color: var(--ink); width: 62px; text-align: center; background: var(--tint); border: 0; border-radius: 6px; padding: 4px 0">?</p>\n<p style="margin: 0; padding: 0 16px 12px; font-size: 15px; color: var(--dim)">Времени в фразе нет, поэтому предлагаю девять утра.</p>\n<div style="padding: 0 16px 8px; display: flex; justify-content: space-between; align-items: center"><button type="button" style="font: inherit; font-weight: 600; color: var(--bg); background: var(--ink); border: 0; border-radius: 8px; min-height: 44px; padding: 0 20px; cursor: pointer">Создать</button><span style="'+KEY+'">Enter</span></div>\n',"Быстрый ввод")
M=lambda s:f'<b style="font-weight: 600; color: var(--ink)">{s}</b>'
small('Search','Ctrl K: поиск',450,"индекс",
 opt("План курсовой",f"как выбор {M('индекса')} в PostgreSQL влияет на скорость","Enter",True)+opt("GIN и полнотекстовый поиск",f"обратный {M('индекс')} хранит слово и список строк","")+opt("Как устроено B-дерево",f"высота {M('индекса')} растёт медленно, как логарифм","")+opt("Создать заметку","«индекс»",""),"Найти или добавить")
# phone
def phone(name,title,active,body):
    links=''.join(f'<a href="{h}.dc.html"{" aria-current="+chr(34)+"page"+chr(34) if n==active else ""} style="flex: 1; min-height: 48px; display: flex; align-items: center; justify-content: center; color: {"var(--ink); font-weight: 600" if n==active else "var(--dim)"}">{n}</a>\n' for n,h in (("Сегодня","PhoneToday"),("Неделя","PhoneToday"),("Заметки","PhoneNotes")))
    links=links.replace('<a href="PhoneToday.dc.html" style="flex: 1; min-height: 48px; display: flex; align-items: center; justify-content: center; color: var(--dim)">Неделя','<a href="#" style="flex: 1; min-height: 48px; display: flex; align-items: center; justify-content: center; color: var(--dim)">Неделя')
    page(name,title,f'''<div class="g" style="{ROOT}; width: 390px; height: 844px; overflow: hidden; display: flex; flex-direction: column; justify-content: space-between">
<main style="padding: 28px 22px 0; min-height: 0; overflow: hidden">
<div style="margin-bottom: 22px">{brand(18)}</div>
{body}</main>
<footer style="padding: 10px 22px 18px; background: var(--bg)">
<label for="q" style="position: absolute; width: 1px; height: 1px; overflow: hidden">Найти или добавить</label>
<input id="q" placeholder="Найти или добавить" style="width: 100%; box-sizing: border-box; font: inherit; color: var(--ink); min-height: 50px; padding: 0 18px; background: var(--tint); border: 0; border-radius: 25px">
<nav aria-label="Разделы" style="display: flex; margin-top: 6px">
{links}</nav>
</footer>
</div>''',P(390,844),NONE)
ph=lambda s:s.replace('grid-template-columns: 64px','grid-template-columns: 50px').replace('gap: 16px','gap: 12px')
phone('PhoneToday','Телефон: сегодня','Сегодня',f'''<h1 style="margin: 0 0 18px; font-size: 28px; line-height: 1.15; font-weight: 600; letter-spacing: -0.02em">Вторник, 12 января</h1>
<ul style="{UL}">
{ph(TODAY)}</ul>
<h2 style="margin: 26px 0 8px; font-size: 16px; font-weight: 600">Приоритеты</h2>
<ul style="margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px">
<li>Дописать введение к курсовой</li>
<li>Разобрать индексы в PostgreSQL</li>
<li>Не пропустить тренировку</li>
</ul>
''')
def big(t,sub,href="#"): return f'<li><a href="{href}" style="display: flex; justify-content: space-between; align-items: center; gap: 16px; min-height: 52px; border-bottom: 1px solid var(--line)"><span>{t}</span><span style="color: var(--dim); font-size: 14px">{sub}</span></a></li>\n'
phone('PhoneNotes','Телефон: папка','Заметки',f'''<a href="#" style="color: var(--dim); min-height: 44px; display: inline-flex; align-items: center">Учёба</a>
<h1 style="margin: 0 0 14px; font-size: 28px; line-height: 1.15; font-weight: 600; letter-spacing: -0.02em">Курсовая</h1>
<ul style="{UL}">
{big("План курсовой","сегодня","PhoneNote.dc.html")}{big("Как устроено B-дерево","вчера")}{big("GIN и полнотекстовый поиск","9 января")}{big("Вопросы руководителю","8 января")}{big("Черновики","папка")}</ul>
''')
phone('PhoneNote','Телефон: заметка','Заметки',f'''<div style="display: flex; justify-content: space-between"><a href="PhoneNotes.dc.html" style="color: var(--dim); min-height: 44px; display: flex; align-items: center">Курсовая</a><button type="button" style="font: inherit; color: var(--dim); background: none; border: 0; padding: 0; min-height: 44px">Править</button></div>
<article style="display: flex; flex-direction: column; gap: 14px">
<h1 style="margin: 0; font-size: 28px; line-height: 1.15; font-weight: 600; letter-spacing: -0.02em">План курсовой</h1>
{ART}
</article>
''')
B={}
def b(f,x,y,w,h,t,**k): B[f+'.dc.html']=dict(x=x,y=y,w=w,h=h,title=t,**k)
E=dict(expand="fill",is_interactive=True)
b('Main',0,0,1280,800,'Сегодня',**E); b('Week',1360,0,1280,800,'Неделя',**E); b('Note',2720,0,1280,800,'Заметка: чтение',**E)
b('Palette',0,1260,1280,800,'Ctrl K: понятная фраза',is_interactive=True); b('Ask',1360,1260,640,300,'Глобальный хоткей: в фразе нет времени'); b('Search',1360,1640,640,450,'Ctrl K: поиск')
b('PhoneToday',0,2520,390,844,'Сегодня',is_interactive=True); b('PhoneNotes',470,2520,390,844,'Папка',is_interactive=True); b('PhoneNote',940,2520,390,844,'Заметка',is_interactive=True)
b('NoteEdit',2720,1260,1280,800,'Заметка: правка',expand="fill",is_interactive=True); b('Dark',1410,2520,1280,800,'Тёмная тема',expand="fill")
c=json.load(open('canvas.json')); c['boards']=B; c['order']=list(B)
T=lambda x,y,t,w:{"x":x,"y":y,"text":t,"kind":"title1","maxW":w}
c['notes']={"desk":T(0,-240,"Компьютер",4000),"quick":T(0,1020,"Быстрый ввод",2000),"edit":T(2720,1020,"Правка",1280),"phone":T(0,2280,"Телефон",1330),"dark":T(1410,2280,"Вечером",1280)}
json.dump(c,open('canvas.json','w'),ensure_ascii=False,indent=1)
