class Recorder extends AudioWorkletProcessor{
 constructor(){super();this.buf=new Float32Array(2048);this.i=0}
 process(inputs){let data=inputs[0]?.[0];if(data)for(let v of data){this.buf[this.i++]=v;if(this.i===2048){this.port.postMessage(this.buf);this.i=0}}return true}
}
registerProcessor('capture',Recorder)
