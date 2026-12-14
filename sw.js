// Device installation uses the network. Never cache staff or restaurant data.
self.addEventListener('fetch', event => {
  if (event.request.mode === 'navigate') {
    event.respondWith(fetch(event.request).catch(() => new Response(
      '<meta charset="utf-8"><meta name="viewport" content="width=device-width"><p>Η σύνδεση με το Ντορέ διακόπηκε.</p><a href="/">Επανασύνδεση</a>',
      {headers: {'Content-Type':'text/html; charset=utf-8'}})));
  }
});
