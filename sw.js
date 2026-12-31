// This cache belongs to this site only. External sources and user files are never cached.
const root=self.registration.scope
const prefix='padbase-'+root+'-'
const version=prefix+'0ba1edd18be5be'
const files=["ds4-e10e99058c60eb.bin","views-0fae9418cb99a4.json","viewer-0580a199861542.js","index.html","players.html"]
const paths=new Set(files.map(f=>new URL(f,root).href))
self.addEventListener('install',event=>{
  event.waitUntil((async()=>{
    const cache=await caches.open(version)
    const clientsOnSite=(await self.clients.matchAll({includeUncontrolled:true,type:'window'}))
      .map(c=>c.url.split('#')[0]).filter(u=>u.startsWith(root))
    const home=clientsOnSite.includes(root)||clientsOnSite.includes(root+'index.html')
    await Promise.allSettled(files.filter(f=>clientsOnSite.includes(root+f)||home&&f!=='players.html'&&!f.endsWith('.json')).map(async file=>{
      const u=new URL(file,root).href
      const res=await fetch(file==='index.html'&&clientsOnSite.includes(root)?root:u,{cache:'force-cache'})
      if(res.ok&&!res.redirected)await cache.put(u,res)
    }))
    await self.skipWaiting()
  })())
})
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    for(const key of await caches.keys())if(key.startsWith(prefix)&&key!==version)await caches.delete(key)
    await self.clients.claim()
  })())
})
self.addEventListener('fetch',event=>{
  const req=event.request
  if(req.method!=='GET'||req.headers.has('range'))return
  const url=req.url===root?root+'index.html':req.url
  if(!paths.has(url))return
  const cache=caches.open(version)
  const hit=cache.then(c=>c.match(url))
  const refresh=hit.then(async saved=>{
    if(saved&&!url.endsWith('.html'))return saved
    const res=await fetch(url)
    if(res.ok&&!res.redirected)await (await cache).put(url,res.clone()).catch(()=>{})
    return res
  })
  event.waitUntil(refresh.then(()=>{},()=>{}))
  event.respondWith(hit.then(saved=>saved||refresh).catch(()=>fetch(req)))
})
