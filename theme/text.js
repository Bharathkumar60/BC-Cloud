/* Blogger turns Telugu inside page scripts into codes such as &#3134; and pop-up messages then show the codes. This puts the letters back. */
(function(){
var R=/&(?:amp;)*#(\d{4,6});/g;
function fix(t){return typeof t=='string'&&t.indexOf('#')>=0?t.replace(R,function(m,n){n=+n;return n>1114111?m:String.fromCodePoint(n)}):t}
['alert','confirm','prompt'].forEach(function(k){var o=window[k];if(o)window[k]=function(m,d){return k=='prompt'?o.call(window,fix(m),d===undefined?'':fix(d)):o.call(window,fix(m))}});
function node(n){
  if(n.nodeType==3){var p=n.parentNode;if(p&&/^(SCRIPT|STYLE|TEXTAREA)$/.test(p.nodeName))return;var v=n.data,w=fix(v);if(w!==v)n.data=w;return}
  if(n.nodeType!=1||/^(SCRIPT|STYLE)$/.test(n.nodeName))return;
  if(n.placeholder){var q=fix(n.placeholder);if(q!==n.placeholder)n.placeholder=q}
  for(var c=n.firstChild;c;c=c.nextSibling)node(c)}
if(window.MutationObserver&&!/state-dashboard/.test(location.pathname))new MutationObserver(function(l){l.forEach(function(m){if(m.type=='characterData')node(m.target);else m.addedNodes.forEach(node)})}).observe(document.documentElement,{childList:true,subtree:true,characterData:true});
})();
