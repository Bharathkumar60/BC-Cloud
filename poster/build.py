import re,sys
S='/root/w/src/';O='/root/w/out/'
import os;os.makedirs(O,exist_ok=True)
js="(function(){\n'use strict';\n"+''.join(open(S+f,encoding='utf8').read() for f in('engine.js','templates.js','logos.js','editor.js'))+"})();\n"
def u(c):
    n=ord(c)
    if n<65536:return '\\u%04x'%n
    n-=65536;return '\\u%04x\\u%04x'%(0xd800+(n>>10),0xdc00+(n&1023))
assert not re.search('[\u0c00-\u0c7f]',js),'Telugu left in the page'
js=''.join(c if ord(c)<128 else u(c) for c in js)
css=open(S+'style.css').read()
assert css.isascii() and '</' not in js.replace('</span>','').replace('</small>','').replace('</svg>',''),1
page='<!-- BC Cloud poster designer. Source: branch site-source, poster/ -->\n<style>\n.bcx-tool:has(#pd){max-width:none;margin:0;padding:0}\n'+css+'</style>\n<div class="pd" id="pd"></div>\n<script>\n//<![CDATA[\n'+js+'//]]>\n</script>\n'
assert page.isascii()
open(O+'poster-page.html','w').write(page)
prev='''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Poster designer preview</title>
<meta name="claude:search" content="A working preview of a Canva-style poster designer. Pick a template, change text, photos, shapes and background, then download the poster as PNG, JPG or PDF.">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>html,body{margin:0;height:100%;color-scheme:light}.pd.pd,.pd.pd.nopanel{height:100vh;height:100dvh;min-height:420px}</style></head><body>
'''
open(O+'preview.html','w').write(prev+page+'</body></html>')
# whole live page with the new content, for tests
live=open('/root/w/poster.html',encoding='utf8').read()
a=live.index("<div class='post-body entry-content'>")+len("<div class='post-body entry-content'>");b=live.index('</html></div></div></div>')+7
open(O+'live-test.html','w').write(live[:a]+page+live[b:])
print(len(page))
