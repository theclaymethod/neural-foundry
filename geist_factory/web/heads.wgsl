// Discrete recurrent heads trained with straight-through estimators.
// Each head holds three binary units, so it can only be in one of eight states.
// `blend` slides the forward pass from tanh to sign while gradients keep tanh.
struct Config {
    items:u32, stride:u32, heads:u32, outputs:u32,
    phrases:u32, length:u32, classes:u32, epoch:u32,
    blend:f32, rate:f32, first:f32, second:f32,
    drop:f32, votesAt:u32, phraseAt:u32, usesAt:u32,
}
@group(0) @binding(0) var<uniform> cfg:Config;
@group(0) @binding(1) var<storage,read> data:array<u32>;
@group(0) @binding(2) var<storage,read_write> w:array<f32>;
@group(0) @binding(3) var<storage,read_write> grad:array<f32>;
@group(0) @binding(4) var<storage,read_write> signal:array<f32>;
@group(0) @binding(5) var<storage,read_write> history:array<f32>;
@group(0) @binding(6) var<storage,read_write> moments:array<f32>;
@group(0) @binding(7) var<storage,read_write> loss:array<f32>;
const B=3u;
const S=8u;
const O=7u;
const LINK=26u*B;
const SHIFT=LINK+B*B;
const VOTE=SHIFT+B;
const HEAD=VOTE+S*O;
const CODES=O+1u;
const STATES=8u;
const K=6u;
const TABLES=STATES*CODES*(STATES+K);
const CELL=STATES+CODES;
const SMOOTH=0.05;
// An item stores its length, its weight and a target for each class first.
const LETTERS=2u+CODES;

fn bias()->u32{return cfg.heads*HEAD;}
fn tables()->u32{return bias()+O;}
fn binary(z:f32)->f32{
    let soft=tanh(z);
    return soft+cfg.blend*(select(-1.0,1.0,z>=0.0)-soft);
}
fn whole(v:f32,limit:f32)->f32{
    if(cfg.blend==0.0){return v;}
    return round(clamp(v*8.0,-limit,limit))/8.0;
}
fn kept(item:u32,head:u32)->f32{
    var h=(item*73856093u)^(head*19349663u)^(cfg.epoch*83492791u);
    h=(h^(h>>16u))*73244475u;
    h=(h^(h>>16u))*73244475u;
    h=h^(h>>16u);
    return select(0.0,1.0/(1.0-cfg.drop),f32(h&65535u)>=cfg.drop*65536.0);
}
fn symbol(item:u32,head:u32,n:u32,t:u32)->u32{
    return data[item*cfg.stride+LETTERS+select(t,n-1u-t,head*2u>=cfg.heads)];
}
fn weigh(h:array<f32,3>)->array<f32,8>{
    var p:array<f32,8>;
    for(var s=0u;s<S;s++){
        p[s]=1.0;
        for(var j=0u;j<B;j++){p[s]*=0.5+select(-0.5,0.5,((s>>j)&1u)==1u)*h[j];}
    }
    return p;
}

@compute @workgroup_size(64)
fn readWords(@builtin(global_invocation_id) id:vec3u) {
    if(id.x>=cfg.items*cfg.heads){return;}
    let item=id.x/cfg.heads;
    let head=id.x%cfg.heads;
    let n=data[item*cfg.stride];
    let p=head*HEAD;
    let past=id.x*cfg.stride*B;
    var h:array<f32,3>;
    for(var t=0u;t<n;t++){
        let c=symbol(item,head,n,t);
        var next:array<f32,3>;
        for(var j=0u;j<B;j++){
            var z=w[p+c*B+j]+w[p+SHIFT+j];
            for(var k=0u;k<B;k++){z+=w[p+LINK+j*B+k]*h[k];}
            next[j]=z;
        }
        for(var j=0u;j<B;j++){
            history[past+t*B+j]=next[j];
            h[j]=binary(next[j]);
        }
    }
    let states=weigh(h);
    let live=kept(item,head);
    for(var k=0u;k<cfg.outputs;k++){
        var sum=0.0;
        for(var s=0u;s<S;s++){sum+=states[s]*whole(w[p+VOTE+s*O+k],7.0);}
        signal[cfg.votesAt+id.x*O+k]=sum*live;
    }
}

fn total(item:u32,k:u32)->f32{
    var sum=whole(w[bias()+k],56.0);
    for(var g=0u;g<cfg.heads;g++){sum+=signal[cfg.votesAt+(item*cfg.heads+g)*O+k];}
    return sum;
}

@compute @workgroup_size(64)
fn count(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if(i>=cfg.items){return;}
    var z:array<f32,8>;
    var high=0.0;
    let n=cfg.outputs+1u;
    for(var k=1u;k<n;k++){z[k]=total(i,k-1u);high=max(high,z[k]);}
    var sum=0.0;
    for(var k=0u;k<n;k++){sum+=exp(z[k]-high);}
    var best=0u;
    for(var k=1u;k<n;k++){if(z[k]>z[best]){best=k;}}
    if(cfg.phrases>0u){
        for(var k=0u;k<n;k++){
            let p=exp(z[k]-high)/sum;
            signal[i*2u*CODES+k]=p;
            signal[i*2u*CODES+CODES+k]=p+cfg.blend*(select(0.0,1.0,k==best)-p);
        }
        return;
    }
    let scale=bitcast<f32>(data[i*cfg.stride+1u]);
    var gap=0.0;
    for(var k=0u;k<n;k++){
        let goal=bitcast<f32>(data[i*cfg.stride+2u+k]);
        if(goal>0.0){gap+=goal*(log(goal)-(z[k]-high-log(sum)));}
        signal[i*2u*CODES+k]=scale*(exp(z[k]-high)/sum-goal);
    }
    loss[i]=scale*gap;
}

fn move_at(s:u32,c:u32)->u32{return tables()+(s*CODES+c)*(STATES+K);}

@compute @workgroup_size(16)
fn readPhrases(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if(i>=cfg.phrases){return;}
    let at=cfg.phraseAt+i*cfg.length;
    let n=data[at];
    let label=data[at+1u];
    let store=cfg.items*cfg.heads*cfg.stride*B+i*cfg.length*CELL;
    let g=cfg.items*cfg.heads*HEAD+i*TABLES;
    for(var j=0u;j<TABLES;j++){grad[g+j]=0.0;}
    var state:array<f32,8>;
    state[0]=1.0;
    for(var t=0u;t<n;t++){
        let word=data[at+3u+t];
        var next:array<f32,8>;
        for(var s=0u;s<STATES;s++){history[store+t*CELL+s]=state[s];}
        for(var s=0u;s<STATES;s++){
            for(var c=0u;c<CODES;c++){
                let mass=state[s]*signal[word*2u*CODES+CODES+c];
                if(mass==0.0){continue;}
                let row=jump(s,c);
                for(var r=0u;r<STATES;r++){next[r]+=mass*row[r];}
            }
        }
        state=next;
    }
    let last=data[at+2u+n];
    var z:array<f32,6>;
    let before=store+(n-1u)*CELL;
    for(var s=0u;s<STATES;s++){for(var c=0u;c<CODES;c++){
        let mass=history[before+s]*signal[last*2u*CODES+CODES+c];
        for(var k=0u;k<cfg.classes;k++){z[k]+=mass*w[move_at(s,c)+STATES+k];}
    }}
    var high=z[0];
    for(var k=1u;k<cfg.classes;k++){high=max(high,z[k]);}
    var sum=0.0;
    for(var k=0u;k<cfg.classes;k++){sum+=exp(z[k]-high);}
    let scale=bitcast<f32>(data[at+2u]);
    loss[i]=-scale*(z[label]-high-log(sum));
    var err:array<f32,6>;
    for(var k=0u;k<cfg.classes;k++){
        let goal=(1.0-SMOOTH)*select(0.0,1.0,k==label)+SMOOTH/f32(cfg.classes);
        err[k]=scale*(exp(z[k]-high)/sum-goal);
    }
    var ds:array<f32,8>;
    for(var t=n;t>0u;t--){
        let now=store+(t-1u)*CELL;
        let word=data[at+2u+t];
        var back:array<f32,8>;
        var dx:array<f32,8>;
        for(var s=0u;s<STATES;s++){for(var c=0u;c<CODES;c++){
            let x=signal[word*2u*CODES+CODES+c];
            let reach=history[now+s];
            let p=move_at(s,c);
            var flow=0.0;
            if(t==n){
                for(var k=0u;k<cfg.classes;k++){
                    flow+=err[k]*w[p+STATES+k];
                    grad[g+p-tables()+STATES+k]+=reach*x*err[k];
                }
            } else {
                let row=jump(s,c);
                let soft=chance(s,c);
                var mean=0.0;
                for(var r=0u;r<STATES;r++){flow+=ds[r]*row[r];mean+=ds[r]*soft[r];}
                for(var r=0u;r<STATES;r++){
                    grad[g+p-tables()+r]+=reach*x*soft[r]*(ds[r]-mean);
                }
            }
            back[s]+=x*flow;
            dx[c]+=reach*flow;
        }}
        for(var c=0u;c<CODES;c++){history[now+STATES+c]=dx[c];}
        ds=back;
    }
}
fn chance(s:u32,c:u32)->array<f32,8>{
    let p=move_at(s,c);
    var high=w[p];
    for(var r=1u;r<STATES;r++){high=max(high,w[p+r]);}
    var row:array<f32,8>;
    var sum=0.0;
    for(var r=0u;r<STATES;r++){row[r]=exp(w[p+r]-high);sum+=row[r];}
    for(var r=0u;r<STATES;r++){row[r]/=sum;}
    return row;
}
fn jump(s:u32,c:u32)->array<f32,8>{
    var row=chance(s,c);
    var best=0u;
    for(var r=1u;r<STATES;r++){if(row[r]>row[best]){best=r;}}
    for(var r=0u;r<STATES;r++){row[r]+=cfg.blend*(select(0.0,1.0,r==best)-row[r]);}
    return row;
}

// Add up every use of a word, then pass the sum back through its soft code.
@compute @workgroup_size(64)
fn gatherWords(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if(i>=cfg.items){return;}
    var dx:array<f32,8>;
    let store=cfg.items*cfg.heads*cfg.stride*B;
    for(var u=data[cfg.usesAt+i];u<data[cfg.usesAt+i+1u];u++){
        let at=store+data[u]*CELL+STATES;
        for(var c=0u;c<CODES;c++){dx[c]+=history[at+c];}
    }
    var mean=0.0;
    for(var c=0u;c<CODES;c++){mean+=dx[c]*signal[i*2u*CODES+c];}
    for(var c=0u;c<CODES;c++){
        signal[i*2u*CODES+c]*=dx[c]-mean;
    }
}

@compute @workgroup_size(64)
fn learnWords(@builtin(global_invocation_id) id:vec3u) {
    if(id.x>=cfg.items*cfg.heads){return;}
    let item=id.x/cfg.heads;
    let head=id.x%cfg.heads;
    let n=data[item*cfg.stride];
    let p=head*HEAD;
    let g=id.x*HEAD;
    let past=id.x*cfg.stride*B;
    for(var j=0u;j<HEAD;j++){grad[g+j]=0.0;}
    let live=kept(item,head);
    if(live==0.0){return;}
    var h:array<f32,3>;
    for(var j=0u;j<B;j++){h[j]=binary(history[past+(n-1u)*B+j]);}
    let states=weigh(h);
    var dh:array<f32,3>;
    for(var s=0u;s<S;s++){
        var flow=0.0;
        for(var k=0u;k<cfg.outputs;k++){
            let err=live*signal[item*2u*CODES+k+1u];
            let v=w[p+VOTE+s*O+k];
            flow+=err*whole(v,7.0);
            if(cfg.blend==0.0||abs(v*8.0)<=7.0){grad[g+VOTE+s*O+k]=err*states[s];}
        }
        for(var j=0u;j<B;j++){
            var rest=select(-0.5,0.5,((s>>j)&1u)==1u);
            for(var i=0u;i<B;i++){
                if(i!=j){rest*=0.5+select(-0.5,0.5,((s>>i)&1u)==1u)*h[i];}
            }
            dh[j]+=flow*rest;
        }
    }
    for(var t=n;t>0u;t--){
        let c=symbol(item,head,n,t-1u);
        var back:array<f32,3>;
        for(var j=0u;j<B;j++){
            let soft=tanh(history[past+(t-1u)*B+j]);
            let dz=dh[j]*(1.0-soft*soft);
            grad[g+c*B+j]+=dz;
            grad[g+SHIFT+j]+=dz;
            if(t>1u){for(var k=0u;k<B;k++){
                grad[g+LINK+j*B+k]+=dz*binary(history[past+(t-2u)*B+k]);
                back[k]+=dz*w[p+LINK+j*B+k];
            }}
        }
        dh=back;
    }
}

// AdamW. The small transition tables learn ten times faster than the readers.
@compute @workgroup_size(64)
fn optimize(@builtin(global_invocation_id) id:vec3u) {
    let j=id.x;
    let size=tables()+select(0u,TABLES,cfg.phrases>0u);
    if(j>=size){return;}
    var g=0.0;
    var rate=cfg.rate;
    if(j<bias()){
        for(var i=0u;i<cfg.items;i++){g+=grad[(i*cfg.heads+j/HEAD)*HEAD+j%HEAD];}
    } else if(j<tables()){
        let k=j-bias();
        for(var i=0u;i<cfg.items;i++){
            if(k<cfg.outputs){g+=signal[i*2u*CODES+k+1u];}
        }
    } else {
        rate*=10.0;
        for(var i=0u;i<cfg.phrases;i++){
            g+=grad[cfg.items*cfg.heads*HEAD+i*TABLES+j-tables()];
        }
    }
    let m=0.9*moments[2u*j]+0.1*g;
    let v=0.99*moments[2u*j+1u]+0.01*g*g;
    moments[2u*j]=m;
    moments[2u*j+1u]=v;
    w[j]=w[j]*(1.0-0.01*rate)-rate*(m*cfg.first)/(sqrt(v*cfg.second)+1e-8);
}
