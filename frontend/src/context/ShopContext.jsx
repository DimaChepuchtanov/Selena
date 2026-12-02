import {createContext,useContext,useEffect,useRef,useState} from 'react';
import {useAuth} from './AuthContext';
import {cartApi} from '../api/profile';
import {guestKey,normalizeGuest,guestAdd,cartTotal} from '../utils/cartState';
const Context=createContext(null);
const read=(k,d)=>{try{return JSON.parse(localStorage.getItem(k)||'null')??d;}catch{return d;}};
const write=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v));return true;}catch{return false;}};
function token(){if(crypto.randomUUID)return crypto.randomUUID();const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;const s=Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');return s.slice(0,8)+'-'+s.slice(8,12)+'-'+s.slice(12,16)+'-'+s.slice(16,20)+'-'+s.slice(20);}
export function ShopProvider({children}){
 const auth=useAuth(),scope=auth.status==='authenticated'?auth.user.uuid:auth.status==='guest'?'guest':'unavailable';
 const guest=scope==='guest',owner=guest||scope==='unavailable'?null:scope;
 const [state,setState]=useState({scope:null,cart:[],loading:true,error:'',notice:''});
 const [cartOpen,setCartOpen]=useState(false),[favorites,setFavorites]=useState(()=>read(guestKey,{}).favorites||[]);
 const version=useRef(0),queue=useRef(Promise.resolve()),scopeRef=useRef(scope);scopeRef.current=scope;
 const visible=state.scope===scope?state:{cart:[],loading:true,error:'',notice:''};
 const pendingKey=owner?'selena-cart-transfer:'+owner:null;
 const active=v=>v===version.current&&scopeRef.current===scope;
 const setCart=(cart,notice='')=>setState({scope,cart,loading:false,error:'',notice});
 const local=()=>normalizeGuest(read(guestKey,{}).cart);
 function saveGuest(cart){write(guestKey,{...read(guestKey,{}),cart});setCart(cart);}
 async function load(v){
  if(!active(v))return;
  if(!owner){setCart(guest?local():[]);return;}
  let pending=read(pendingKey,null);
  if(!pending&&local().length){
   pending={token:token(),items:local().map(({id,quantity})=>({id,quantity}))};
   if(!write(pendingKey,pending))throw Error('Не удалось сохранить перенос корзины.');
   write(guestKey,{...read(guestKey,{}),cart:[]});
  }
  const data=pending?await cartApi.merge(owner,pending):await cartApi.get(owner);
  if(pending){try{localStorage.removeItem(pendingKey);}catch{/* idempotent receipt */}}
  if(active(v))setCart(data.items,data.adjusted?.length?'Количество некоторых товаров изменено из-за остатков.':'');
 }
 function enqueue(job){const v=version.current;queue.current=queue.current.catch(()=>{}).then(()=>active(v)&&job(v)).catch(e=>{if(active(v))setState(s=>({scope,cart:s.scope===scope?s.cart:[],loading:false,error:e.message,notice:''}));});return queue.current;}
 const refresh=()=>enqueue(load);
 useEffect(()=>{
  ++version.current;queue.current=Promise.resolve();setState({scope,cart:[],loading:true,error:'',notice:''});setCartOpen(false);refresh();
  const focus=()=>refresh(),storage=e=>{if(guest&&e.key===guestKey)refresh();};
  window.addEventListener('focus',focus);window.addEventListener('storage',storage);
  return()=>{++version.current;window.removeEventListener('focus',focus);window.removeEventListener('storage',storage);};
 },[scope]);
 function mutate(id,method,n,p){
  if(scope==='unavailable'||visible.loading)return;
  if(guest){
   const items=local();
   if(method==='POST')saveGuest(guestAdd(items,p,n));
   else if(method==='DELETE')saveGuest(items.filter(i=>i.id!==id));
   else saveGuest(items.map(i=>i.id===id?{...i,quantity:Math.max(1,Math.min(n,i.stock||10000))}:i));
   return;
  }
  return enqueue(async v=>{if(read(pendingKey,null))await load(v);if(!active(v))return;const data=await cartApi.item(owner,id,method,n);if(active(v))setCart(data.items);});
 }
 function addToCart(p,n=1){setCartOpen(true);return mutate(p.id,'POST',n,p);}
 function toggleFavorite(id){setFavorites(old=>{const next=old.includes(id)?old.filter(x=>x!==id):[...old,id];write(guestKey,{...read(guestKey,{}),favorites:next});return next;});}
 const cart=visible.cart;
 return <Context.Provider value={{cart,cartOpen,setCartOpen,favorites,toggleFavorite,addToCart,removeFromCart:id=>mutate(id,'DELETE'),setQuantity:(id,n)=>mutate(id,'PUT',n),refresh,cartCount:cart.reduce((n,i)=>n+i.quantity,0),total:cartTotal(cart),loading:visible.loading,error:visible.error,notice:visible.notice,canEdit:scope!=='unavailable'&&!visible.loading}}>{children}</Context.Provider>;
}
export const useShop=()=>useContext(Context);
