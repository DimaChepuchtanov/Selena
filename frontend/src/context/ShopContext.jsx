import {createContext,useContext,useEffect,useRef,useState} from 'react';
import {useAuth} from './AuthContext';
import {cartApi} from '../api/profile';
import {guestKey,normalizeGuest,guestAdd,cartTotal,selectedItems,selectedTotal,cartPayload,cartChanges,applySelection} from '../utils/cartState';
const Context=createContext(null),changeKey='selena-cart-changed';
const read=(k,d)=>{try{return JSON.parse(localStorage.getItem(k)||'null')??d;}catch{return d;}};
const write=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v));return true;}catch{return false;}};
function token(){if(crypto.randomUUID)return crypto.randomUUID();const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;const s=Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');return s.slice(0,8)+'-'+s.slice(8,12)+'-'+s.slice(12,16)+'-'+s.slice(16,20)+'-'+s.slice(20);}
const withGuestLock=fn=>navigator.locks?.request?navigator.locks.request('selena-guest-cart',fn):fn();
const local=()=>normalizeGuest(read(guestKey,{}).cart);
function saveLocal(items){
 if(!write(guestKey,{...read(guestKey,{}),cart:items}))throw Error('Не удалось сохранить корзину в браузере.');
}
const signalChange=owner=>write(changeKey,{owner,token:token()});
async function retryNetwork(fn){try{return await fn();}catch(e){if(e instanceof TypeError)return fn();throw e;}}
export function ShopProvider({children}){
 const auth=useAuth(),scope=auth.status==='authenticated'?auth.user.uuid:auth.status==='guest'?'guest':'unavailable';
 const guest=scope==='guest',owner=guest||scope==='unavailable'?null:scope;
 const [state,setState]=useState({scope:null,cart:[],loading:true,error:'',notice:''});
 const [pendingSelection,setPendingSelection]=useState(null);
 const [cartOpen,setCartOpen]=useState(false),[favorites,setFavorites]=useState(()=>read(guestKey,{}).favorites||[]);
 const version=useRef(0),queue=useRef(Promise.resolve()),scopeRef=useRef(scope),busyRef=useRef(0),[busy,setBusy]=useState(false);
 scopeRef.current=scope;
 const visible=state.scope===scope?state:{cart:[],loading:true,error:'',notice:''};
 const pendingKey=owner?'selena-cart-transfer:'+owner:null;
 const active=v=>v===version.current&&scopeRef.current===scope;
 function setCart(cart,notice='',compare=false){
  setState(s=>({scope,cart,loading:false,error:'',notice:notice||(compare&&s.scope===scope&&cartChanges(s.cart,cart)?'Цены или наличие товаров обновились.':compare&&s.scope===scope?s.notice:'')}));
 }
 async function freshGuest(items){
  if(!items.length)return [];
  return (await cartApi.quote(cartPayload(items))).items;
 }
 async function load(v){
  if(!active(v))return;
  if(!owner){
   if(!guest){setCart([]);return;}
   await withGuestLock(async()=>{
    if(!active(v))return;
    const items=local(),updated=await freshGuest(items);
    if(active(v)){
     // Avoid storage event loops when reconciliation did not change persisted data.
     if(JSON.stringify(items)!==JSON.stringify(updated))saveLocal(updated);
     setCart(updated,'',true);
    }
   });
   return;
  }
  const data=await withGuestLock(async()=>{
   if(!active(v))return null;
   let pending=read(pendingKey,null);
   if(!pending&&local().length){
    pending={token:token(),items:cartPayload(local())};
    if(!write(pendingKey,pending))throw Error('Не удалось сохранить перенос корзины.');
    saveLocal([]);
   }
   if(!pending)return cartApi.get(owner);
   // If a previous clear failed, remove only the matching persisted transfer.
   if(JSON.stringify(cartPayload(local()))===JSON.stringify(pending.items))saveLocal([]);
   const result=await retryNetwork(()=>cartApi.merge(owner,pending));
   try{localStorage.removeItem(pendingKey);}catch{/* server receipt prevents duplicate merge */}
   signalChange(owner);
   return result;
  });
  if(active(v)&&data)setCart(data.items,data.adjusted?.length?'Некоторые товары не перенесены полностью из-за наличия.':'',true);
 }
 function enqueue(job,mutation=false){
  const v=version.current;
  if(mutation){busyRef.current++;setBusy(true);}
  queue.current=queue.current.catch(()=>{}).then(()=>active(v)&&job(v)).catch(e=>{
   if(active(v))setState(s=>({scope,cart:s.scope===scope?s.cart:guest?local():[],loading:false,error:e.message,notice:''}));
  }).finally(()=>{if(mutation&&active(v)){setPendingSelection(null);busyRef.current=Math.max(0,busyRef.current-1);setBusy(busyRef.current>0);}});
  return queue.current;
 }
 const refresh=()=>enqueue(load);
 useEffect(()=>{
  ++version.current;queue.current=Promise.resolve();busyRef.current=0;setBusy(false);setPendingSelection(null);
  setState({scope,cart:[],loading:true,error:'',notice:''});setCartOpen(false);refresh();
  const focus=()=>refresh(),storage=e=>{if((guest&&e.key===guestKey)||(owner&&e.key===changeKey&&read(changeKey,{}).owner===owner))refresh();};
  const onVisible=()=>{if(document.visibilityState==='visible')refresh();};
  window.addEventListener('focus',focus);window.addEventListener('storage',storage);document.addEventListener('visibilitychange',onVisible);
  const timer=setInterval(()=>{if(document.visibilityState==='visible'&&!busyRef.current)refresh();},20000);
  return()=>{++version.current;clearInterval(timer);window.removeEventListener('focus',focus);window.removeEventListener('storage',storage);document.removeEventListener('visibilitychange',onVisible);};
 },[scope]);
 useEffect(()=>{if(cartOpen&&!busyRef.current)refresh();},[cartOpen]);
 function mutate(kind,id,value,p){
  if(scope==='unavailable'||visible.loading||busyRef.current)return;
  // Keep the server snapshot intact; overlay the pending choice until completion.
  if(kind==='select')setPendingSelection({scope,ids:id,selected:value});
  return enqueue(async v=>{
   if(guest){
    await withGuestLock(async()=>{
     if(!active(v))return;
     let items=local();
     if(kind==='clear')items=[];
     else if(kind==='delete')items=items.filter(i=>i.id!==id);
     else if(kind==='select')items=applySelection(items,id,value);
     else {
      items=await freshGuest(items);
      if(!active(v))return;
      setCart(items,'',true);
      const current=items.find(i=>i.id===id);
      if(kind==='add'){
       const row=(await freshGuest([{id,quantity:1,selected:true}]))[0];
       if(!active(v))return;
       if(!row?.available||(current?.quantity||0)+value>Math.min(row.stock,10000))throw Error('Недостаточно товара в наличии.');
       if(!current&&items.length>=100)throw Error('В корзине не может быть больше 100 разных товаров.');
       items=guestAdd(items,{...row,images:[row.image]},value);
      }else if(current){
       const n=current.quantity+value;
       if(n<1||n>10000||(value>0&&n>current.stock))throw Error('Недостаточно товара в наличии.');
       items=items.map(i=>i.id===id?{...i,quantity:n,available:n<=i.stock&&i.stock>0}:i);
      }
     }
     if(!active(v))return;
     saveLocal(items);setCart(items);
    });
    return;
   }
   if(read(pendingKey,null))await load(v);
   if(!active(v))return;
   let data;
   const key=token();
   try{
    if(kind==='clear')data=await cartApi.clear(owner);
    else if(kind==='select')data=await cartApi.select(owner,id,value);
    else if(kind==='delete')data=await cartApi.item(owner,id,'DELETE');
    else data=await retryNetwork(()=>cartApi.item(owner,id,kind==='add'?'POST':'PATCH',kind==='add'?{quantity:value,token:key}:{delta:value,token:key}));
   }catch(e){
    if(e.status===409||kind==='select'){
     // Reconcile after an ambiguous network failure; otherwise roll back to the last snapshot.
     try{const fresh=await cartApi.get(owner);if(active(v))setCart(fresh.items);}catch{/* keep last confirmed state */}
    }
    throw e;
   }
   signalChange(owner);
   if(active(v))setCart(data.items);
  },true);
 }
 function addToCart(p,n=1){setCartOpen(true);return mutate('add',p.id,n,p);}
 function orderChanged(){if(owner){signalChange(owner);return refresh();}}
 function toggleFavorite(id){setFavorites(old=>{const next=old.includes(id)?old.filter(x=>x!==id):[...old,id];write(guestKey,{...read(guestKey,{}),favorites:next});return next;});}
 const cart=pendingSelection?.scope===scope?applySelection(visible.cart,pendingSelection.ids,pendingSelection.selected):visible.cart,chosen=selectedItems(cart);
 return <Context.Provider value={{cart,cartOpen,setCartOpen,favorites,toggleFavorite,addToCart,removeFromCart:id=>mutate('delete',id),changeQuantity:(id,n)=>mutate('delta',id,n),selectItems:(ids,selected)=>mutate('select',ids,selected),clearCart:()=>mutate('clear'),refresh,orderChanged,cartCount:cart.reduce((n,i)=>n+i.quantity,0),total:cartTotal(cart),selectedTotal:selectedTotal(cart),selectedCount:chosen.reduce((n,i)=>n+i.quantity,0),loading:visible.loading,error:visible.error,notice:visible.notice,busy,canEdit:scope!=='unavailable'&&!visible.loading&&!busy}}>{children}</Context.Provider>;
}
export const useShop=()=>useContext(Context);
