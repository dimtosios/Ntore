// Run node extra.cjs path/to/Echo10.zip with regression.cjs alongside it.
const source=require('fs').readFileSync(__dirname+'/regression.cjs','utf8')
function add(){
 test('Stop retains an already requested speaker estimate',async()=>{
  const delayed=deferred(),b=await setup({auto:true,voice:()=>delayed.promise})
  await b.pcm(910);await b.pcm(850,0)
  assert.equal(b.rows().length,1)
  b.el('mic').onclick();await b.wait(80)
  delayed.release('[0,1]');await b.wait(1400)
  assert.equal(b.roles(),'1')
 })
 test('Coach from a previous session cannot block first suggestion refinement after reset',async()=>{
  const delayed=deferred(),b=await setup({coach:i=>i?'Πώς σας φαίνεται η δοκιμή;':delayed.promise})
  await b.pcm(640);await b.pcm(1200,0)
  assert.equal(b.calls.filter(x=>x.name==='coach').length,1)
  b.el('reset').onclick();await b.run('active=true;ctx=audio;localStart(epoch)');b.run('begin(epoch)')
  await b.pcm(640);await b.pcm(1200,0)
  delayed.release('Πώς σας φαίνεται η δοκιμή;');await b.wait(3000)
  assert.equal(b.calls.filter(x=>x.name==='coach').length,2)
 })
 test('Selecting automatic during startup cannot throw',async()=>{
  const b=await setup({started:false})
  b.run('active=true;ctx=audio')
  b.el('speaker').value='-1';b.el('speaker').onchange()
 })
}
eval(source.slice(0,source.indexOf('for(const rate of [44100'))+';('+add.toString()+')()\n'+source.slice(source.indexOf(';(async()=>{')))
