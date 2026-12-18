// Camera-space triangle rasterizer for the demonstration only. Dimensions in mm.
// Surface coordinates: +x viewer right, +y toward the lens, +z up.
// The solver's anatomical X is reversed exactly once, at the camera boundary.
#include <algorithm>
#include <cmath>
#include <vector>
#include <cstdint>
using std::max;
using std::min;
using std::abs;
using std::pow;
using std::exp;
constexpr double pi=3.141592653589793;
struct V{
    double x,y,z;
    V operator+(V b) const{return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b) const{return {x-b.x,y-b.y,z-b.z};}
    V operator*(double k) const{return {x*k,y*k,z*k};}
    double dot(V b)const{return x*b.x+y*b.y+z*b.z;}
    V cross(V b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    V unit()const{return (*this)*(1./sqrt(1e-20+dot(*this)));}
};
double sat(double x){return max(0.,min(x,1.));}
double sq(double x){return x*x;}
double g(double x,double w){return exp(-sq(x/w));}
double s(double t){t=sat(t);return t*t*(3-2*t);}
V mix(V a,V b,double t){return a+(b-a)*sat(t);}
struct Vertex{V p,c; double gloss=1.; V n={}; double smooth=0;};
struct Scene{
    int width,height;
    double *d;
    unsigned char *pixels;
    std::vector<float> depth;
    double scale;
    V transform(V v){
        V q={d[1],d[2],d[3]};
        V a={-v.x,v.y,v.z};
        V w=q.cross(a)*2;
        V r=a+w*d[0]+q.cross(w);
        return {-r.x,r.y,r.z};
    }
    V world(V a){return transform(a)+V{-d[4],d[5],d[6]};}
    V project(V p){
        double k=scale*740./(740.-p.y);
        return {width*.5+p.x*k,height*d[15]-p.z*k,p.y};
    }
    V illuminate(V n,V c,double gloss){
        if(gloss<0)return c;
        n=n.unit();
        if(n.y<0)n=n*(-1.);
        auto l=V{-.48,.65,.59};
        double diffuse=sat(.35+.65*n.dot(l)),rim=sat(n.dot({.79,-.48,.46}));
        double fill=sat(n.dot({.74,.37,-.45}));
        V base={c.x*(.43+.65*diffuse),c.y*(.37+.69*diffuse),c.z*(.36+.64*diffuse)};
        double spec=pow(sat(n.dot({-.265,.905,.332})),25)*gloss;
        return base+V{39,32,22}*spec+V{86,108,113}*sq(rim)+V{16,23,29}*fill;
    }
    void tri(const Vertex &a,const Vertex &b,const Vertex &c){
        V ab=b.p-a.p, ac=c.p-a.p;
        double det=ab.x*ac.y-ab.y*ac.x;
        if(abs(det)<1.e-9)return;
        int x0=max(0,(int)ceil(min({a.p.x,b.p.x,c.p.x}))),x1=min(width-1,(int)max({a.p.x,b.p.x,c.p.x}));
        int y0=max(0,(int)ceil(min({a.p.y,b.p.y,c.p.y}))),y1=min(height-1,(int)max({a.p.y,b.p.y,c.p.y}));
        double inv=1/det;
        for(int y=y0;y<=y1;y++){
            double dy=y-a.p.y;
            double u=((x0-a.p.x)*ac.y-dy*ac.x)*inv,v=(dy*ab.x-(x0-a.p.x)*ab.y)*inv;
            for(int x=x0;x<=x1;x++,u+=ac.y*inv,v-=ab.y*inv){
                if(u< -1e-8||v< -1e-8||u+v>1.00000001)continue;
                int i=y*width+x;
                float z=a.p.z+u*ab.z+v*ac.z;
                if(z<=depth[i])continue;
                depth[i]=z;
                auto color=a.c+(b.c-a.c)*u+(c.c-a.c)*v;
                pixels[i*3]=min(255.,max(0.,color.x));
                pixels[i*3+1]=min(255.,max(0.,color.y));
                pixels[i*3+2]=min(255.,max(0.,color.z));
            }
        }
    }
    template<class F> void patch(int nx,int ny,F f,bool rigid=true){
        int stride=nx+1;
        std::vector<Vertex> a(stride*(ny+1));
        for(int j=0;j<=ny;j++)for(int i=0;i<=nx;i++){
            auto &b=a[j*stride+i];b=f(double(i)/nx,double(j)/ny);
            if(rigid)b.p=world(b.p);
        }
        for(int j=0;j<=ny;j++)for(int i=0;i<=nx;i++){
            int n=j*stride+i;
            V u=a[n+(i<nx)].p-a[n-(i>0)].p;
            V v=a[n+(j<ny)*stride].p-a[n-(j>0)*stride].p;
            V normal=u.cross(v).unit();
            if(normal.y<0)normal=normal*(-1.);
            if(a[n].smooth>0)normal=mix(normal,transform(a[n].n),a[n].smooth);
            a[n].c=illuminate(normal,a[n].c,a[n].gloss);
        }
        for(auto &b:a)b.p=project(b.p);
        for(int j=0;j<ny;j++)for(int i=0;i<nx;i++){
            Vertex *b=&a[j*stride+i];
            tri(b[0],b[1],b[stride]);tri(b[1],b[stride+1],b[stride]);
        }
    }
    double radius(double z){
        return 81.*sqrt(max(.00001,1.-sq((z-8.)/111.)))*(1.-.083*g(z+58.,29.)+.10*g(z+96.,20.));
    }
    double base(double x,double z){
        double a=abs(x),h=sqrt(max(0.,1.-sq((z-8.)/111.)));
        double w=radius(z);
        double facial=sqrt(max(0.,1.-sq(x/w)));
        double y=-72.+h*(87.*facial+10.*facial*(1.-facial));
        y+=s(facial*4.)*(
            4.1*g(z-17.,9.)*g(a-32.,27.) -7.6*g(z,12.)*g(a-31.,20.)
            +6.5*g(z+26.,17.)*g(a-43.,24.)
            +12.*g(z+6.,30.)*g(x,9.5)+19.*g(z+28.,10.)*g(x,10.3)
            +6.*g(z+31.,5.)*g(a-11.,5.)-3.*g(z+38.,4.)*g(x,13.)
            +11.*g(z+58.,20.)*g(x,36.)+19.*g(z+86.,16.)*g(x,33.)
            +5.*g(z+75.,25.)*g(a-28.,26.));
        double m=z+56.-2.1*sq(x/23.)-.58*g(a-5.,4.);
        y+=g(x,21.)*(3.7*g(m-2.2,3.)+4.1*g(m+3.3,3.)-1.8*g(m,1.1));
        return y;
    }
    V skin(double x,double z){
        double a=abs(x);
        V c={225,168,133};
        c=mix(c,{197,105,83},.48*g(z+26.,17.)*g(a-46.,21.)+.37*g(z+29.,9.)*g(x,17.));
        c=mix(c,{161,86,66},.50*g(z-1.,12.)*g(a-32.,22.));
        c=mix(c,{147,77,59},.45*g(z+37.,3.)*g(x,16.));
        c=mix(c,{88,44,37},.95*g(z+34.,1.8)*g(a-8.,3.3));
        double m=z+56.-2.1*sq(x/23.)-.58*g(a-5.,4.);
        c=mix(c,{165,78,68},.9*g(m,5.)*g(x,21.));
        c=mix(c,{79,37,34},g(m,1.1)*s((24-a)/5.));
        c=mix(c,{111,55,43},.55*g(a-21.,3.5)*g(z+54.,3.2));
        return c;
    }
    void body(){
        patch(128,46,[&](double u,double v)->Vertex{
            double a=(2*u-1)*pi,z=-190.+145.*v;
            double r=39.+5.*sq(v)+8.*s((-z-103.)/19.)+71.*s((-z-115.)/41.);
            V p={sin(a)*r,-68.+cos(a)*r,z};
            V c=skin(p.x,z)*(.57+.31*s((-z-52.)/50.));
            if(z< -105)c=V{43,80,89}*(1.-.6*g(z+121.,4.));
            return {p,c,.22};
        },false);
        for(int side:{-1,1})patch(44,48,[&](double u,double v)->Vertex{
            double a=(2*u-1)*pi,b=pi*(v-.5),z=-19.+29.*sin(b);
            double x=side*(77.+12.*sin(a)*cos(b)+3.*sin(b));
            double y=-61.+cos(a)*cos(b)*10.;
            double w=sq((abs(x)-81)/8.)+sq((z+16.)/21.);
            return {{x,y-5*g(w,.45),z},mix({202,132,102},{131,68,51},g(w,.48)),.3};
        });
        patch(198,172,[&](double u,double v)->Vertex{
            double a=(2.*u-1.)*pi,z=-103.+222.*v,x=radius(z)*sin(a);
            double y=(cos(a)>=0)?base(x,z):(-72.+cos(a)*radius(z)*1.29);
            return {{x,y,z},skin(x,z),.48};
        });
        for(int side:{-1,1}){
            patch(60,9,[&](double u,double v)->Vertex{
                double x=side*(13.+45.*u),k=2.*v-1.;
                double z=18.8+4.7*sin(3.4*u)-.6*u+2.35*k*pow(sin(pi*u),.32)*(1.35-u);
                return {{x,base(x,z)+.45+.42*(1.-k*k),z},{66,42,36},.16};
            });
        }
        patch(66,5,[&](double u,double v)->Vertex{
            double x=46.*u-23.,z=-56.+2.1*sq(x/23.)+.58*g(abs(x)-5.,4.)+1.62*(v-.5)*pow(sin(pi*u),.42);
            return {{x,base(x,z)+.36,z},{86,40,36},0.};
        });
    }
    void eye(int side){
        double center=side*32.,R=15.25;
        int index=side>0?7:10;
        V axis={-d[index],d[index+1],d[index+2]};
        V radial=V{0,0,1}.cross(axis).unit(),up=axis.cross(radial);
        double lift=axis.z*R,open=1.-d[13];
        auto gap=[&](double x,bool top){
            double r=x/14.45;
            return r*.95+(1.-r*r)*((top?.81:.48)*lift-1.76+open*(top?6.83:-3.70));
        };
        auto white=[&](double x,double z){return sqrt(max(.001,R*R-x*x-z*z));};
        patch(148,72,[&](double u,double v)->Vertex{
            double x=(2*u-1.)*14.45,z=gap(x,false)*(1-v)+gap(x,true)*v;
            double y=white(x,z);
            V n=V{side*x,y,z}*(1./R);
            double angle=atan2(n.dot(up),n.dot(radial));
            double r=R*sqrt(max(0.,1.-sq(n.dot(axis))));
            double f=.48+.19*sin(angle*39.+r*.26)+.17*sin(angle*75.+r*.4)+.13*sin(angle*18.+r*.79);
            double pattern=f*(.43+.57*g(r-4.,2.7));
            V iris=mix({17,58,61},{73,170,158},pattern-.24*n.z);
            iris=mix(iris,{140,103,52},.53*g(r-3.2,.76));
            iris=mix(iris,{22,42,46},s((r-5.2)/.73));
            iris=mix({7,14,19},iris,s((r-2.69)/.25));
            V c=mix(iris,{251,245,234},s((r-6.11)/.42));
            double edge=(gap(x,true)-z)*.25;
            V nw=transform(n);
            c=c*((.70+.30*s(edge))*(1.-.18*pow(abs(x)/14.45,4.))*(.80+.22*sat(.52-.34*nw.x+.57*nw.z)));
            c=mix(c,{245,253,255},.96*g(nw.x+.18,.077)*g(nw.z-.21,.070)+.58*g(nw.x+.065,.03)*g(nw.z-.23,.03)+.15*g(nw.x-.28,.063)*g(nw.z+.22,.11));
            return {{center+side*x,y,z},c,-1.};
        });
        for(bool top:{true,false})patch(94,25,[&](double u,double v)->Vertex{
            double dx=(2*u-1.)*14.45,r=dx/14.45;
            double x=side*(32.+dx*(1.+.69*v));
            double z=gap(dx,top)+(top?1.:-1.)*v*(top?20.:22.)*sqrt(max(0.,1.-r*r));
            double y=base(x,z)+.22;
            double w=sqrt(max(0.,R*R-sq(x-center)-z*z))+.30;
            double k=8.;
            double t=max(0.,w-y)+.25*k*sq(sat(1.-abs(w-y)/k));
            y+=(t+.67*g(v-.086,.079)*(1.-r*r))*s((1.-v)*2.);
            V N=V{base(x-.5,z)-base(x+.5,z),1.,base(x,z-.5)-base(x,z+.5)}.unit();
            V c=mix(mix({189,117,96},skin(x,z),s(v*3.1)),{111,55,40},top?.49*g(v-.34,.05)*s((1.-abs(r))*3.):.15*g(v-.11,.06));
            c=mix(top?V{57,31,28}:V{132,67,55},c,s(v*(top?14.:26.)));
            return {{x,y,z},c,.32,N,s((v-.19)*2.9)};
        });
    }
    void draw(){
        for(int y=0;y<height;y++)for(int x=0;x<width;x++){
            int i=3*(y*width+x);
            double a=(x-.53*width)/height,b=(y-.47*height)/height;
            double h=sat(1.-1.07*(a*a+b*b));
            pixels[i]=12+18*h*h;pixels[i+1]=23+32*h*h;pixels[i+2]=32+35*h*h;
        }
        body();eye(-1);eye(1);
    }
};
extern "C" void draw(int w,int h, double* d, unsigned char* rgb){
    Scene scene{w,h,d,rgb,std::vector<float>(w*h,-2000.f),h/d[14]};
    scene.draw();
}
