import {hydrateLauncher} from './launcher-registry.mjs';
import {ageLabel} from './age.mjs';
export {ageLabel};
if(typeof customElements!=='undefined'){
  class AuggieBar extends HTMLElement {
    connectedCallback(){
      if(this._ready)return;
      const fallback=this.querySelector('a[data-auggie-version-fallback]');
      const dialog=this.querySelector('dialog');
      if(!fallback||!dialog||typeof dialog.showModal!=='function')return;
      this._ready=true;
      const version=document.createElement('button');
      version.type='button';version.className='au-version';
      version.dataset.auggie='version';version.textContent=fallback.textContent.trim();
      version.setAttribute('aria-haspopup','dialog');
      fallback.replaceWith(version);
      version.addEventListener('click',()=>{
        if(!dialog.open){dialog.showModal();dialog.scrollTop=0;}
      });
      dialog.addEventListener('close',()=>{
        const active=document.activeElement;
        // Native dialogs usually restore focus synchronously. A deferred close
        // must not steal it back from a control the reader has already reached.
        if(active===document.body||dialog.contains(active))version.focus();
      });
      const launcher=this.querySelector('.au-launcher');
      void hydrateLauncher(this, launcher);
      launcher?.addEventListener('keydown',event=>{
        if(event.key==='Escape'&&launcher.open){launcher.open=false;launcher.querySelector('summary').focus();event.stopPropagation();}
      });
      launcher?.addEventListener('focusout',event=>{
        if(event.relatedTarget&&!launcher.contains(event.relatedTarget))launcher.open=false;
      });
      // ArrowDown on the trigger opens the menu and moves to the first app;
      // a click anywhere outside closes it.
      launcher?.querySelector('summary')?.addEventListener('keydown',event=>{
        if(event.key!=='ArrowDown')return;
        event.preventDefault();launcher.open=true;
        launcher.querySelector('.au-launcher-menu a')?.focus();
      });
      if(launcher){
        this._outside=event=>{if(launcher.open&&!launcher.contains(event.target))launcher.open=false;};
        document.addEventListener('click',this._outside);
      }
      const published=this.querySelector('time[data-auggie=last-pub]');
      if(published?.dateTime&&this.dataset.release==='published'){
        const refresh=()=>{published.textContent=ageLabel(published.dateTime);};
        refresh();this._timer=setInterval(refresh,60000);
      }
    }
    disconnectedCallback(){clearInterval(this._timer);if(this._outside)document.removeEventListener('click',this._outside);}
  }
  if(!customElements.get('auggie-bar'))customElements.define('auggie-bar',AuggieBar);
  if(!customElements.get('auggie-crumbs'))customElements.define('auggie-crumbs',class extends HTMLElement{});
  // Footer: its version link becomes a button that opens the bar's changelog
  // dialog when one is on the page. Without the bar or JavaScript the link
  // still points at readable history.
  class AuggieFooter extends HTMLElement {
    connectedCallback(){
      if(this._ready)return;
      const link=this.querySelector('a[data-auggie=changelog]');
      const dialog=document.querySelector('auggie-bar dialog.au-release');
      if(!link||!dialog||typeof dialog.showModal!=='function')return;
      this._ready=true;
      const button=document.createElement('button');
      button.type='button';button.className='au-footer-changelog';
      button.dataset.auggie='changelog';button.textContent=link.textContent.trim();
      button.setAttribute('aria-haspopup','dialog');
      link.replaceWith(button);
      button.addEventListener('click',()=>{if(!dialog.open){dialog.showModal();dialog.scrollTop=0;}});
    }
  }
  if(!customElements.get('auggie-footer'))customElements.define('auggie-footer',AuggieFooter);
  // Account: a native disclosure already works without JavaScript. The
  // upgrade only closes it on Escape and when focus leaves.
  class AuggieAccount extends HTMLElement {
    connectedCallback(){
      const menu=this.querySelector('details.au-account');
      if(!menu||this._ready)return;
      this._ready=true;
      menu.addEventListener('keydown',event=>{
        if(event.key==='Escape'&&menu.open){menu.open=false;menu.querySelector('summary').focus();event.stopPropagation();}
      });
      menu.addEventListener('focusout',event=>{
        if(event.relatedTarget&&!menu.contains(event.relatedTarget))menu.open=false;
      });
    }
  }
  if(!customElements.get('auggie-account'))customElements.define('auggie-account',AuggieAccount);
}
