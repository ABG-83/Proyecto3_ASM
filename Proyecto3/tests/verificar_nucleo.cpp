#include <iostream>
#include "ControlCore.h"
int main(){const char* r=control::selftest();if(r){std::cerr<<r<<'\n';return 1;}std::cout<<"PASS: ControlCore selftest\n";control::PeriodWindow w;w.reset(8);unsigned count,dt;while(std::cin>>count>>dt){if(w.add(dt)){std::cout<<count<<' '<<w.rpm()<<' '<<w.lo<<' '<<w.hi<<' '<<w.quality()<<' '<<w.rawWithinLimit(120)<<'\n';w.reset(8);}}}
