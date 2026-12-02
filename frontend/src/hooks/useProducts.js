import {useEffect,useState} from 'react';
import {getProducts} from '../api/catalog';

export function useProducts(category='all'){
  const [state,setState]=useState({category:null,items:[],pending:true,error:''});
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    let active=true;
    setState({category,items:[],pending:true,error:''});
    getProducts(category,{signal:controller.signal})
      .then(items=>{if(active)setState({category,items,pending:false,error:''});})
      .catch(error=>{if(active&&error.name!=='AbortError')setState({category,items:[],pending:false,error:error.message});});
    return ()=>{active=false;controller.abort();};
  },[category,revision]);
  return {...(state.category===category?state:{items:[],pending:true,error:''}),retry:()=>setRevision(n=>n+1)};
}
