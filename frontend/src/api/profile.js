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
 item:(owner,id,method,quantity)=>profileRequest('cart/items/'+encodeURIComponent(id)+'/',{owner,method,payload:quantity===undefined?undefined:{quantity}}),
};
