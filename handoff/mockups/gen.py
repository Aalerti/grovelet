HEAD='''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>%s</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600&display=swap">
<style>
body{margin:0}
.g{--bg:#ffffff;--ink:#16171a;--dim:#5b5d63;--line:#e3e3e0;--tint:#f3f3f1;--block:#e9e9e6;--signal:#b53b05}
.g.dark{--bg:#141517;--ink:#f1f1ef;--dim:#adafb4;--line:#2b2c30;--tint:#1f2023;--block:#2a2b2f;--signal:#ff8a4c}
a{color:inherit;text-decoration:none}a:hover{color:var(--ink)}
</style>
</helmet>
'''
TAIL='''
</x-dc>
<script type="text/x-dc" data-dc-script data-props='%s'>
class Component extends DCLogic {
%s
}
</script>
</body>
</html>
'''
ROOT="background: var(--bg); color: var(--ink); font-family: 'Golos Text', system-ui, sans-serif; font-size: 16px; line-height: 1.5; box-sizing: border-box"
def brand(size=22,extra=''):
    d=round(size*0.27)
    return f'<span style="display: inline-flex; align-items: baseline; gap: 2px; font-size: {size}px; font-weight: 600; letter-spacing: -0.02em; line-height: 1.3; color: var(--ink){extra}">Grovelet<span aria-hidden="true" style="width: {d}px; height: {d}px; border-radius: 50%; background: #d7261b"></span></span>'
def nav(active):
    out=''
    for name,href in (("Сегодня","Main"),("Неделя","Week"),("Заметки","Note")):
        if name==active:
            out+=f'<a href="{href}.dc.html" aria-current="page" style="color: var(--ink); font-weight: 600; min-height: 44px; display: flex; align-items: center">{name}</a>\n'
        else:
            out+=f'<a href="{href}.dc.html" style="color: var(--dim); min-height: 44px; display: flex; align-items: center">{name}</a>\n'
    return f'''<header style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 32px">
<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 4px 44px">
{brand()}
<nav aria-label="Разделы" style="display: flex; gap: 28px">
{out}</nav>
</div>
<a href="Palette.dc.html" style="color: var(--dim); min-height: 44px; display: flex; align-items: center; gap: 12px"><span>Найти или добавить</span><span style="font-size: 14px; border: 1px solid var(--line); border-radius: 6px; padding: 2px 8px">Ctrl K</span></a>
</header>
'''
def page(name,title,body,props,logic):
    open(name+'.dc.html','w').write(HEAD%title+body+TAIL%(props,logic))

ROW='display: grid; grid-template-columns: 64px minmax(0, 1fr) auto; gap: 16px; align-items: baseline; padding: 11px 0'
def row(t,title,side='',past=False,strong=False):
    c='color: var(--dim)' if past else 'color: var(--ink)'
    w='; font-weight: 600' if strong else ''
    deco=''
    sc='var(--signal)' if strong else 'var(--dim)'
    return f'<li style="{ROW}"><span style="color: var(--dim); font-variant-numeric: tabular-nums">{t}</span><span style="{c}{w}{deco}">{title}</span><span style="color: {sc}; font-size: 14px">{side}</span></li>\n'
NOW='<li aria-label="Сейчас 12:40" style="display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 16px; align-items: center; padding: 7px 0"><span style="color: var(--signal); font-weight: 600; font-variant-numeric: tabular-nums">12:40</span><span style="height: 2px; background: var(--signal)"></span></li>\n'
UL='list-style: none; margin: 0; padding: 0'
TODAY=row('09:00','Лекция: базы данных','1 ч 30 мин',past=True)+row('11:00','Созвон по курсовой','заметка',past=True)+NOW+row('15:00','Стоматолог','через 2 ч 20 мин',strong=True)+row('18:00','Позвонить маме','напоминание')+row('19:00','Тренировка','1 ч')

if __name__=='__main__':
    main=f'''<div class="g {{{{theme}}}}" style="{ROOT}; min-height: 800px; padding: 28px clamp(20px, 5vw, 64px) 48px; display: flex; flex-direction: column; gap: 56px">
{nav("Сегодня")}<main style="display: flex; flex-wrap: wrap; gap: 48px 96px; width: 100%; max-width: 1152px; margin: 0 auto">
<section aria-label="События дня" style="flex: 1 1 400px; min-width: 0">
<h1 style="margin: 0 0 28px; font-size: 40px; line-height: 1.1; font-weight: 600; letter-spacing: -0.02em">Вторник, 12 января</h1>
<ul style="{UL}">
{TODAY}</ul>
<h2 style="margin: 28px 0 8px; font-size: 16px; font-weight: 600">Завтра</h2>
<ul style="{UL}">
{row('10:00','Практика: ОС','1 ч 30 мин')}{row('14:00','Отдать книги в библиотеку','напоминание')}</ul>
<h2 style="margin: 28px 0 8px; font-size: 16px; font-weight: 600">Четверг, 14 января</h2>
<ul style="{UL}">
{row('09:00','Лекция: базы данных','1 ч 30 мин')}{row('18:00','Английский','1 ч')}</ul>
</section>
<section aria-label="Заметка дня" style="flex: 1 1 400px; min-width: 0; padding-top: 72px; display: flex; flex-direction: column; gap: 32px">
<div>
<h2 style="margin: 0 0 10px; font-size: 16px; font-weight: 600">Приоритеты</h2>
<ul style="margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px">
<li>Дописать введение к курсовой</li>
<li>Разобрать индексы в PostgreSQL</li>
<li>Не пропустить тренировку</li>
</ul>
</div>
<div>
<h2 style="margin: 0 0 10px; font-size: 16px; font-weight: 600">Мысли</h2>
<p style="margin: 0; max-width: 34em">На созвоне решили сузить тему: вместо всех видов индексов беру только B-дерево и GIN. Подробности в <a href="Note.dc.html" style="color: var(--ink); text-decoration: underline; text-decoration-color: var(--dim); text-underline-offset: 3px">План курсовой</a>.</p>
</div>
<p style="margin: 0; color: var(--dim)">Пиши здесь…</p>
</section>
</main>
</div>'''
    page('Main','Сегодня',main,'{"dark":{"editor":"boolean","default":false},"$preview":{"width":1280,"height":800}}',"renderVals() {\nreturn { theme: this.props.dark ? 'dark' : '' };\n}")
