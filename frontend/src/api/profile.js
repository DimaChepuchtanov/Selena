import {request,ensureCsrfToken} from './client';
export const getMe=({signal}={})=>request('/api/me/',{signal,cache:'no-store'});
export async function profileRequest(path,{owner,method='GET',payload}={}){
 const headers={'X-Selena-Account':owner};
 if(method!=='GET'){headers['X-CSRFToken']=await ensureCsrfToken();headers['Content-Type']='application/json';}
 return request('/api/profile/'+path,{method,headers,cache:'no-store',...(payload===undefined?{}:{body:JSON.stringify(payload)})});
}
export const getDelivery=owner=>profileRequest('delivery/',{owner});
export const saveDelivery=(owner,service,payload)=>profileRequest('delivery/'+service+'/',{owner,method:'PUT',payload});
export const getOrders=(owner,scope)=>profileRequest('orders/?scope='+scope,{owner});
export const getOrder=(owner,id)=>profileRequest('orders/'+encodeURIComponent(id)+'/',{owner});
export const cartApi={
 get:owner=>profileRequest('cart/',{owner}),
 merge:(owner,payload)=>profileRequest('cart/merge/',{owner,method:'POST',payload}),
 item:(owner,id,method,payload)=>profileRequest('cart/items/'+encodeURIComponent(id)+'/',{owner,method,payload}),
 clear:owner=>profileRequest('cart/',{owner,method:'DELETE'}),
 select:(owner,ids,selected)=>profileRequest('cart/',{owner,method:'PATCH',payload:{ids,selected}}),
 quote:async items=>request('/api/cart/quote/',{method:'POST',headers:{'X-CSRFToken':await ensureCsrfToken(),'Content-Type':'application/json'},body:JSON.stringify({items}),cache:'no-store'}),
};

export const getCheckout=owner=>profileRequest('orders/checkout/',{owner});
export const submitOrder=(owner,payload)=>profileRequest('orders/',{owner,method:'POST',payload});
export const cancelOrder=(owner,id)=>profileRequest('orders/'+encodeURIComponent(id)+'/cancel/',{owner,method:'POST',payload:{}});

export const getMessengers=owner=>profileRequest('messengers/',{owner});
export const messengerAction=(owner,provider,payload)=>profileRequest('messengers/'+provider+'/',{owner,method:'POST',payload});
export const unlinkMessenger=(owner,provider)=>profileRequest('messengers/'+provider+'/',{owner,method:'DELETE'});

export const searchCities=(owner,q)=>profileRequest('delivery/cities/?q='+encodeURIComponent(q),{owner});
export const searchPoints=(owner,code)=>profileRequest('delivery/points/?city_code='+encodeURIComponent(code),{owner});
export const estimateDelivery=(owner,payload)=>profileRequest('delivery/estimate/',{owner,method:'POST',payload});

export const checkTracking=(owner,id)=>profileRequest('orders/'+encodeURIComponent(id)+'/tracking/',{owner,method:'POST',payload:{}});
