#pragma once
#include <algorithm>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
namespace lp::setup {
struct Component {
 std::string id, label;
 std::vector<std::string> required;
 bool additional=false;
};
using Catalog=std::vector<Component>;
class Selection {
 const Catalog& catalog_;
 std::set<std::string> selected_;
 bool authorized_=false;
 const Component& find(const std::string& id) const {
  auto it=std::find_if(catalog_.begin(),catalog_.end(),[&](const auto& c){return c.id==id;});
  if(it==catalog_.end())throw std::runtime_error("Unknown component");
  return *it;
 }
 void enable(const std::string& id) {
  const auto& c=find(id);
  if(!selected_.insert(id).second)return;
  for(const auto& dep:c.required)enable(dep);
 }
public:
 explicit Selection(const Catalog& catalog):catalog_(catalog){}
 bool has(const std::string& id) const{return selected_.contains(id);}
 void authorize(bool value){authorized_=value;}
 void set(const std::string& id,bool value){
  find(id);
  if(value){enable(id);return;}
  selected_.erase(id);
  bool changed;
  do{
   changed=false;
   for(const auto& c:catalog_)if(has(c.id))for(const auto& dep:c.required)
    if(!has(dep)){selected_.erase(c.id);changed=true;break;}
  }while(changed);
 }
 bool needsKey() const{
  return std::any_of(catalog_.begin(),catalog_.end(),[&](const auto& c){return c.additional&&has(c.id);});
 }
 bool installAllowed() const{return !needsKey()||authorized_;}
 const auto& selected() const{return selected_;}
};
}
