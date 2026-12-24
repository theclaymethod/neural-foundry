// One invocation per word, followed by one invocation per parameter.
// Each hidden unit learns its own recurrent link and input alphabet.
struct Config { count:u32, stride:u32, classes:u32, rate:f32 }
@group(0) @binding(0) var<uniform> cfg:Config;
@group(0) @binding(1) var<storage,read> data:array<u32>;
@group(0) @binding(2) var<storage,read> w:array<f32>;
@group(0) @binding(3) var<storage,read_write> history:array<f32>;
@group(0) @binding(4) var<storage,read_write> grad:array<f32>;
@group(0) @binding(5) var<storage,read_write> loss:array<f32>;
@group(0) @binding(6) var<storage,read_write> updated:array<f32>;
const D=12u;
const R=26u*D;
const OUT=R+D;
const P=OUT+6u*(D+1u);

@compute @workgroup_size(32)
fn forwardBackward(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if(i>=cfg.count){return;}
    let a=i*cfg.stride;
    let n=data[a];
    let label=data[a+1u];
    let base=a*D;
    let g=i*P;
    for(var j=0u;j<P;j++){grad[g+j]=0.0;}
    for(var t=0u;t<n;t++){
        let c=data[a+2u+t]*D;
        for(var j=0u;j<D;j++){
            let h=base+t*D+j;
            history[h+D]=tanh(w[c+j]+w[R+j]*history[h]);
        }
    }
    var logits:array<f32,6>;
    var high=-1e20;
    for(var k=0u;k<cfg.classes;k++){
        let p=OUT+k*(D+1u);
        var z=w[p+D];
        for(var j=0u;j<D;j++){z+=history[base+n*D+j]*w[p+j];}
        logits[k]=z;
        high=max(high,z);
    }
    var total=0.0;
    for(var k=0u;k<cfg.classes;k++){total+=exp(logits[k]-high);}
    loss[i]=high-logits[label]+log(total);
    var dh:array<f32,12>;
    for(var k=0u;k<cfg.classes;k++){
        let p=OUT+k*(D+1u);
        let err=exp(logits[k]-high)/total-select(0.0,1.0,k==label);
        grad[g+p+D]=err;
        for(var j=0u;j<D;j++){
            grad[g+p+j]=err*history[base+n*D+j];
            dh[j]+=err*w[p+j];
        }
    }
    for(var t=n;t>0u;t--){
        let c=data[a+1u+t]*D;
        for(var j=0u;j<D;j++){
            let h=base+t*D+j;
            let dz=dh[j]*(1.0-history[h]*history[h]);
            grad[g+c+j]+=dz;
            grad[g+R+j]+=dz*history[h-D];
            dh[j]=dz*w[R+j];
        }
    }
}

@compute @workgroup_size(64)
fn optimize(@builtin(global_invocation_id) id:vec3u) {
    let j=id.x;
    if(j>=P){return;}
    var sum=0.0;
    for(var i=0u;i<cfg.count;i++){sum+=grad[i*P+j];}
    updated[j]=w[j]-cfg.rate*sum/f32(cfg.count);
}
