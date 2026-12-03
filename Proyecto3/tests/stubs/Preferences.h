#pragma once
struct Preferences {
  bool begin(const char*,bool){return true;}
  int putInt(const char*,int){return 4;}
  int getInt(const char*,int value){return value;}
  void end(){}
};
