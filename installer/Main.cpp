#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <commctrl.h>
#include <shlobj.h>
#include <shellapi.h>
#include <bcrypt.h>
#include <array>
#include <cstdio>
#include <cwchar>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include "Model.h"
#include "WorkerReply.h"
#include "SettingsPreview.h"
#include "Generated.h"
namespace fs=std::filesystem;
using namespace lp::setup;
namespace {
HWND window,backButton,nextButton,cancelButton,statusControl,headingControl;
HFONT font,titleFont;
std::vector<HWND> pageControls;
std::vector<HWND> checks;
std::vector<std::wstring> installations;
HWND gameEdit=nullptr,keyEdit=nullptr,fullCheck=nullptr,settingsList=nullptr;
std::wstring game,token,status;
enum Page { Folder,Modules,Settings,Review,Installing,Complete };
Page page=Folder;
SettingsPreview settings;
bool resetSettings=false;
bool hasSettings(){return !settings.rows.empty()||settings.omitted;}
bool busy=false,rendering=false,validKey=false,discovered=false;
int pageWidth=680,pageHeight=230;
int dpi=96;
int pixel(int value){return MulDiv(value,dpi,96);}
Selection selection(catalog);
fs::path base;
constexpr UINT JobDone=WM_APP+1;
struct Job {std::string mode,input;bool ok=false;std::wstring result;};
std::wstring wide(const std::string& s){
 if(s.empty())return {};
 int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.data(),int(s.size()),nullptr,0);
 if(!n)return L"Invalid response encoding.";
 std::wstring out(n,0);MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),out.data(),n);return out;
}
std::string utf8(const std::wstring& s){
 if(s.empty())return {};
 int n=WideCharToMultiByte(CP_UTF8,0,s.data(),int(s.size()),nullptr,0,nullptr,nullptr);
 std::string out(n,0);WideCharToMultiByte(CP_UTF8,0,s.data(),int(s.size()),out.data(),n,nullptr,nullptr);return out;
}
std::string quote(const std::wstring& s){
 std::string out="\"";
 for(unsigned char c:utf8(s)){
  if(c=='\\'||c=='\"'){out+='\\';out+=char(c);}
  else if(c<32){char escaped[7];std::snprintf(escaped,sizeof(escaped),"\\u%04x",unsigned(c));out+=escaped;}
  else out+=char(c);
 }
 return out+'\"';
}
std::wstring text(HWND control){
 int n=GetWindowTextLengthW(control);std::wstring out(n+1,0);GetWindowTextW(control,out.data(),n+1);out.resize(n);return out;
}
std::wstring commandQuote(const std::wstring& s){
 std::wstring out=L"\"";unsigned slashes=0;
 for(wchar_t c:s){if(c==L'\\'){++slashes;continue;}out.append(slashes*(c==L'\"'?2:1),L'\\');slashes=0;if(c==L'\"')out+=L'\\';out+=c;}
 out.append(slashes*2,L'\\');return out+L'\"';
}
std::string fileHash(const fs::path& path){
 HANDLE file=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_SEQUENTIAL_SCAN,nullptr);
 if(file==INVALID_HANDLE_VALUE)throw std::runtime_error("Installer file is missing. Extract the complete archive.");
 BCRYPT_ALG_HANDLE algorithm=nullptr;BCRYPT_HASH_HANDLE hash=nullptr;
 if(BCryptOpenAlgorithmProvider(&algorithm,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0){CloseHandle(file);throw std::runtime_error("SHA256 is unavailable.");}
 if(BCryptCreateHash(algorithm,&hash,nullptr,0,nullptr,0,0)<0){BCryptCloseAlgorithmProvider(algorithm,0);CloseHandle(file);throw std::runtime_error("SHA256 initialization failed.");}
 std::array<unsigned char,65536> buffer;DWORD count=0;bool ok=true;
 for(;;){if(!ReadFile(file,buffer.data(),DWORD(buffer.size()),&count,nullptr)){ok=false;break;}if(!count)break;if(BCryptHashData(hash,buffer.data(),count,0)<0){ok=false;break;}}
 std::array<unsigned char,32> digest{};if(BCryptFinishHash(hash,digest.data(),DWORD(digest.size()),0)<0)ok=false;
 BCryptDestroyHash(hash);BCryptCloseAlgorithmProvider(algorithm,0);CloseHandle(file);
 if(!ok)throw std::runtime_error("Cannot verify installer files.");
 std::string result;result.reserve(64);constexpr char digits[]="0123456789abcdef";
 for(unsigned char b:digest){result+=digits[b>>4];result+=digits[b&15];}return result;
}
void verifyHost(){
 for(const auto& file:hostFiles)if(fileHash(base/file.name)!=file.hash)throw std::runtime_error("Installer integrity check failed. Extract a fresh copy of the complete installer archive.");
}
HWND control(const wchar_t* klass,const std::wstring& label,DWORD style,int x,int y,int w,int h,int id=0){
 auto item=CreateWindowExW((style&WS_BORDER)?WS_EX_CLIENTEDGE:0,klass,label.c_str(),WS_CHILD|WS_VISIBLE|style,pixel(x),pixel(y),pixel(w),pixel(h),window,reinterpret_cast<HMENU>(INT_PTR(id)),GetModuleHandleW(nullptr),nullptr);
 SendMessageW(item,WM_SETFONT,reinterpret_cast<WPARAM>(font),TRUE);pageControls.push_back(item);return item;
}
void label(const std::wstring& s,int x,int y,int w,int h){control(L"STATIC",s,0,x,y,w,h);}
void setStatus(const std::wstring& s){status=s;SetWindowTextW(statusControl,status.c_str());ShowWindow(statusControl,status.empty()?SW_HIDE:SW_SHOW);}
void render();
void resizePage(int width,int height){
 pageWidth=width;pageHeight=height;
 RECT bounds{0,0,pixel(width),pixel(height)};AdjustWindowRect(&bounds,WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,FALSE);
 RECT current,work;GetWindowRect(window,&current);SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0);
 const int w=bounds.right-bounds.left,h=bounds.bottom-bounds.top;
 SetWindowPos(window,nullptr,std::clamp(current.left,work.left,std::max(work.left,work.right-w)),std::clamp(current.top,work.top,std::max(work.top,work.bottom-h)),w,h,SWP_NOZORDER|SWP_NOACTIVATE);
 MoveWindow(headingControl,pixel(28),pixel(16),pixel(width-56),pixel(27),TRUE);
 MoveWindow(statusControl,pixel(28),pixel(height-92),pixel(width-56),pixel(30),TRUE);
 MoveWindow(backButton,pixel(width-332),pixel(height-44),pixel(94),pixel(28),TRUE);
 MoveWindow(nextButton,pixel(width-236),pixel(height-44),pixel(94),pixel(28),TRUE);
 MoveWindow(cancelButton,pixel(width-122),pixel(height-44),pixel(94),pixel(28),TRUE);
}
void updateChecks(){
 bool full=true;
 for(size_t i=0;i<catalog.size();++i){SendMessageW(checks[i],BM_SETCHECK,selection.has(catalog[i].id)?BST_CHECKED:BST_UNCHECKED,0);if(!catalog[i].additional&&!selection.has(catalog[i].id))full=false;}
 SendMessageW(fullCheck,BM_SETCHECK,full?BST_CHECKED:BST_UNCHECKED,0);
 bool keys=selection.needsKey();
 for(int id:{50,51,52,53}){auto c=GetDlgItem(window,id);if(c)ShowWindow(c,keys?SW_SHOW:SW_HIDE);}
 EnableWindow(nextButton,!busy&&selection.installAllowed());
}
void execute(Job& job){
 HANDLE inputRead=nullptr,inputWrite=nullptr,outputRead=nullptr,outputWrite=nullptr;
 SECURITY_ATTRIBUTES security{sizeof(security),nullptr,TRUE};
 auto close=[](HANDLE& handle){if(handle){CloseHandle(handle);handle=nullptr;}};
 PROCESS_INFORMATION process{};
 try{
  verifyHost();
  if(!CreatePipe(&inputRead,&inputWrite,&security,0)||!CreatePipe(&outputRead,&outputWrite,&security,0))throw std::runtime_error("Cannot create setup worker pipes.");
  SetHandleInformation(inputWrite,HANDLE_FLAG_INHERIT,0);SetHandleInformation(outputRead,HANDLE_FLAG_INHERIT,0);
  STARTUPINFOW startup{};startup.cb=sizeof(startup);startup.dwFlags=STARTF_USESTDHANDLES|STARTF_USESHOWWINDOW;startup.wShowWindow=SW_HIDE;
  startup.hStdInput=inputRead;startup.hStdOutput=outputWrite;startup.hStdError=outputWrite;
  auto python=base/L"runtime/python.exe";
  std::wstring command=commandQuote(python.wstring())+L" -I -c \"import backend; raise SystemExit(backend.main())\"";
  if(!CreateProcessW(python.c_str(),command.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,base.c_str(),&startup,&process))throw std::runtime_error("Cannot start bundled setup runtime. Extract the complete installer archive.");
  close(inputRead);close(outputWrite);DWORD written=0;
  if(!WriteFile(inputWrite,job.input.data(),DWORD(job.input.size()),&written,nullptr)||written!=job.input.size())throw std::runtime_error("Cannot send setup operation.");
  close(inputWrite);
  std::string output;output.reserve(4096);const auto deadline=GetTickCount64()+(job.mode=="install"?600000:60000);
  for(;;){
   DWORD available=0;
   if(PeekNamedPipe(outputRead,nullptr,0,nullptr,&available,nullptr)&&available){
    std::array<char,4096> chunk;DWORD read=0;
    if(ReadFile(outputRead,chunk.data(),DWORD(std::min<size_t>(chunk.size(),available)),&read,nullptr)&&read){
     if(output.size()+read>65536)throw std::runtime_error("Setup worker response exceeded its limit.");
     output.append(chunk.data(),read);
    }
    continue;
   }
   if(WaitForSingleObject(process.hProcess,50)==WAIT_OBJECT_0){
    // The worker may flush its final reply between the first peek and exit.
    if(PeekNamedPipe(outputRead,nullptr,0,nullptr,&available,nullptr)&&available)continue;
    break;
   }
   if(GetTickCount64()>deadline)throw std::runtime_error("Setup worker timed out. Check your connection and retry.");
  }
  const auto reply=workerReply(output);
  job.ok=reply.ok;job.result=wide(std::string(reply.message));
  if(output.find("\nLPSETUP OK\n")==std::string::npos&&output.find("\nLPSETUP ERROR\n")==std::string::npos){
   DWORD code=0;GetExitCodeProcess(process.hProcess,&code);char detail[192];
   std::snprintf(detail,sizeof(detail),"Setup worker stopped without a result (exit 0x%08lX, %zu response bytes). Check SDK prerequisites and retry.",code,output.size());
   job.result=wide(detail);
  }
 }catch(const std::exception& error){
  job.result=wide(error.what());
  if(process.hProcess&&WaitForSingleObject(process.hProcess,0)!=WAIT_OBJECT_0){TerminateProcess(process.hProcess,1);WaitForSingleObject(process.hProcess,5000);}
 }
 close(inputRead);close(inputWrite);close(outputRead);close(outputWrite);close(process.hThread);close(process.hProcess);
 std::fill(job.input.begin(),job.input.end(),'\0');job.input.clear();
}
void start(const std::string& mode){
 if(busy)return;
 if(page==Folder&&gameEdit)game=text(gameEdit);
 if(page==Modules&&keyEdit)token=text(keyEdit);
 if(mode=="install"){page=Installing;render();}
 auto job=std::make_unique<Job>();job->mode=mode;
 job->input="{\"mode\":\""+mode+"\",\"game\":"+quote(game)+",\"token\":"+quote(token)+",\"reset\":"+(resetSettings?"true":"false")+",\"selected\":[";
 bool first=true;for(const auto& id:selection.selected()){if(!first)job->input+=',';first=false;job->input+=quote(wide(id));}job->input+="]}";
 busy=true;EnableWindow(backButton,FALSE);EnableWindow(nextButton,FALSE);EnableWindow(cancelButton,FALSE);
 for(auto c:pageControls)EnableWindow(c,FALSE);
 setStatus(mode=="discover"?L"Finding game folders...":mode=="validate"?L"Checking key...":mode=="preview"?L"Comparing settings...":L"");
 std::thread([request=job.release()]{std::unique_ptr<Job> owner(request);execute(*owner);PostMessageW(window,JobDone,0,reinterpret_cast<LPARAM>(owner.release()));}).detach();
}
void browse(){
 BROWSEINFOW info{};info.hwndOwner=window;info.lpszTitle=L"Select the GTA IV folder containing GTAIV.exe";info.ulFlags=BIF_RETURNONLYFSDIRS|BIF_NEWDIALOGSTYLE;
 auto result=SHBrowseForFolderW(&info);if(!result)return;std::array<wchar_t,32768> path{};
 if(SHGetPathFromIDListW(result,path.data())){game=path.data();SetWindowTextW(gameEdit,game.c_str());}
 CoTaskMemFree(result);
}
void fillSettings(){
 if(!settingsList)return;
 ListView_DeleteAllItems(settingsList);
 int index=0;
 for(const auto& row:settings.rows){
  std::wstring setting=L"["+row.section+L"] "+row.key;
  std::wstring yours=row.added?L"(not set)":row.yours;
  std::wstring after=row.added||resetSettings?row.shipped:row.yours;
  LVITEMW item{};item.mask=LVIF_TEXT;item.iItem=index;item.pszText=const_cast<wchar_t*>(row.file.c_str());
  ListView_InsertItem(settingsList,&item);
  const std::wstring* cells[]={&setting,&yours,&row.shipped,&after};
  for(int column=0;column<4;++column)ListView_SetItemText(settingsList,index,column+1,const_cast<wchar_t*>(cells[column]->c_str()));
  ++index;
 }
}
void render(){
 rendering=true;
 for(auto c:pageControls)DestroyWindow(c);
 pageControls.clear();checks.clear();gameEdit=keyEdit=fullCheck=settingsList=nullptr;
 const wchar_t* headings[]={L"Select game folder",L"Select components",L"Your settings",L"Ready to install",L"Installing Liberty Patrol",L"Installation complete"};
 SetWindowTextW(headingControl,headings[page]);
 const int heights[]={230,476,500,430,210,160};resizePage(page==Settings?760:680,heights[page]);
 if(page==Folder){
  label(L"Game folder:",28,78,620,20);
  gameEdit=control(L"COMBOBOX",L"",CBS_DROPDOWN|CBS_AUTOHSCROLL|WS_VSCROLL|WS_TABSTOP,28,103,492,180,10);
  for(const auto& path:installations)SendMessageW(gameEdit,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(path.c_str()));
  SetWindowTextW(gameEdit,game.c_str());
  control(L"BUTTON",L"&Browse...",WS_TABSTOP,534,102,118,28,11);
 }else if(page==Settings){
  auto keep=control(L"BUTTON",L"&Keep my values and add new settings",BS_AUTORADIOBUTTON|WS_GROUP|WS_TABSTOP,28,70,700,22,70);
  auto reset=control(L"BUTTON",L"&Use the new default values",BS_AUTORADIOBUTTON,28,94,700,22,71);
  SendMessageW(resetSettings?reset:keep,BM_SETCHECK,BST_CHECKED,0);
  size_t added=0;for(const auto& row:settings.rows)added+=row.added;
  const size_t differ=settings.rows.size()-added;
  std::wstring counts=std::to_wstring(added)+(added==1?L" new setting, ":L" new settings, ")+std::to_wstring(differ)+(differ==1?L" of your values differs from the new default":L" of your values differ from the new defaults");
  if(settings.omitted)counts+=L", "+std::to_wstring(settings.omitted)+L" more not shown";
  control(L"STATIC",counts+L".",WS_GROUP,28,126,704,20); // ends the radio group
  settingsList=control(WC_LISTVIEWW,L"",LVS_REPORT|LVS_SINGLESEL|LVS_NOSORTHEADER|LVS_SHOWSELALWAYS|WS_BORDER|WS_TABSTOP,28,150,704,250,72);
  ListView_SetExtendedListViewStyle(settingsList,LVS_EX_FULLROWSELECT|LVS_EX_GRIDLINES|LVS_EX_DOUBLEBUFFER|LVS_EX_LABELTIP);
  const std::pair<const wchar_t*,int> columns[]={{L"File",118},{L"Setting",184},{L"Yours",122},{L"New default",122},{L"After update",122}};
  for(int i=0;i<5;++i){LVCOLUMNW column{};column.mask=LVCF_TEXT|LVCF_WIDTH;column.cx=pixel(columns[i].second);column.pszText=const_cast<wchar_t*>(columns[i].first);ListView_InsertColumn(settingsList,i,&column);}
  fillSettings();
 }else if(page==Modules){
  fullCheck=control(L"BUTTON",L"&Full Modules",BS_AUTOCHECKBOX|WS_TABSTOP,28,78,320,24,30);
  label(L"Additional Modules",370,80,280,22);
  int core=0,extra=0;
  for(size_t i=0;i<catalog.size();++i){
   const auto& c=catalog[i];int x=c.additional?370:28;int y=c.additional?112+extra++*26:112+core++*22;
   checks.push_back(control(L"BUTTON",wide(c.label),BS_AUTOCHECKBOX|WS_TABSTOP,x,y,c.additional?282:330,23,100+int(i)));
  }
  control(L"STATIC",L"Key:",0,370,157,280,20,50);
  keyEdit=control(L"EDIT",token,WS_BORDER|WS_TABSTOP|ES_AUTOHSCROLL,370,182,280,25,51);
  SendMessageW(keyEdit,EM_SETLIMITTEXT,64,0);
  control(L"BUTTON",L"Get &key",WS_TABSTOP,370,215,132,27,52);
  control(L"BUTTON",validKey?L"Validated":L"&Validate",WS_TABSTOP,514,215,136,27,53);
  auto online=control(L"BUTTON",L"Enable online features (not available yet)",BS_AUTOCHECKBOX,28,363,620,22,54);EnableWindow(online,FALSE);
  updateChecks();
 }else if(page==Review){
  label(L"Game folder:",28,78,620,20);
  control(L"EDIT",game,ES_READONLY|ES_AUTOHSCROLL|WS_BORDER,28,101,624,26,62);
  std::wstring summary=L"Runtime\r\n";
  for(const auto& c:catalog)if(selection.has(c.id))summary+=wide(c.label)+L"\r\n";
  if(hasSettings()){
   bool added=std::any_of(settings.rows.begin(),settings.rows.end(),[](const auto& row){return row.added;});
   summary+=resetSettings?L"\r\nSettings: new default values\r\n":added?L"\r\nSettings: your values kept, new settings added\r\n":L"\r\nSettings: your values kept\r\n";
  }
  label(L"Components:",28,144,620,20);
  control(L"EDIT",summary,ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_BORDER,28,168,624,160,60);
 }else if(page==Installing){
  auto progress=control(PROGRESS_CLASSW,L"",PBS_MARQUEE,28,86,624,22,63);
  SendMessageW(progress,PBM_SETMARQUEE,TRUE,40);
 }else{
  label(L"Start GTA IV to play.",28,78,620,24);
  std::fill(token.begin(),token.end(),L'\0');token.clear();
 }
 EnableWindow(backButton,!busy&&(page==Modules||page==Settings||page==Review));
 EnableWindow(cancelButton,!busy&&page!=Complete);
 SetWindowTextW(nextButton,page==Review?L"&Install":page==Complete?L"&Finish":L"&Next >");
 EnableWindow(nextButton,!busy&&page!=Installing&&(page!=Modules||selection.installAllowed()));
 ShowWindow(nextButton,page==Installing?SW_HIDE:SW_SHOW);
 ShowWindow(backButton,page==Complete?SW_HIDE:SW_SHOW);ShowWindow(cancelButton,page==Complete?SW_HIDE:SW_SHOW);
 if(page==Complete)MoveWindow(nextButton,pixel(pageWidth-122),pixel(pageHeight-44),pixel(94),pixel(28),TRUE);
 setStatus(status);InvalidateRect(window,nullptr,TRUE);
 rendering=false;
}
LRESULT CALLBACK procedure(HWND hwnd,UINT message,WPARAM wp,LPARAM lp){
 switch(message){
 case WM_CREATE:{
  window=hwnd;
  headingControl=CreateWindowExW(0,L"STATIC",L"",WS_CHILD|WS_VISIBLE,pixel(28),pixel(16),pixel(624),pixel(27),hwnd,nullptr,GetModuleHandleW(nullptr),nullptr);
  statusControl=CreateWindowExW(0,L"STATIC",L"",WS_CHILD|WS_VISIBLE,pixel(28),pixel(438),pixel(624),pixel(30),hwnd,nullptr,GetModuleHandleW(nullptr),nullptr);
  SendMessageW(headingControl,WM_SETFONT,reinterpret_cast<WPARAM>(titleFont),TRUE);
 SendMessageW(statusControl,WM_SETFONT,reinterpret_cast<WPARAM>(font),TRUE);
  backButton=CreateWindowExW(0,L"BUTTON",L"< &Back",WS_CHILD|WS_VISIBLE|WS_TABSTOP,pixel(348),pixel(488),pixel(94),pixel(28),hwnd,reinterpret_cast<HMENU>(1),nullptr,nullptr);
  nextButton=CreateWindowExW(0,L"BUTTON",L"&Next >",WS_CHILD|WS_VISIBLE|WS_TABSTOP|BS_DEFPUSHBUTTON,pixel(444),pixel(488),pixel(94),pixel(28),hwnd,reinterpret_cast<HMENU>(2),nullptr,nullptr);
  cancelButton=CreateWindowExW(0,L"BUTTON",L"Cancel",WS_CHILD|WS_VISIBLE|WS_TABSTOP,pixel(558),pixel(488),pixel(94),pixel(28),hwnd,reinterpret_cast<HMENU>(3),nullptr,nullptr);
  for(HWND c:{backButton,nextButton,cancelButton})SendMessageW(c,WM_SETFONT,reinterpret_cast<WPARAM>(font),TRUE);
  render();PostMessageW(hwnd,WM_APP+3,0,0);return 0;
 }
 case WM_APP+3:if(!discovered)start("discover");return 0;
 case WM_COMMAND:{
 int id=LOWORD(wp),event=HIWORD(wp);if(rendering||busy)return 0;
  if(id==51&&event==EN_CHANGE){token=text(keyEdit);validKey=false;selection.authorize(false);SetWindowTextW(GetDlgItem(window,53),L"&Validate");updateChecks();return 0;}
  if(id==10&&(event==CBN_EDITCHANGE||event==CBN_SELCHANGE)){
   if(event==CBN_SELCHANGE){auto index=SendMessageW(gameEdit,CB_GETCURSEL,0,0);if(index>=0&&size_t(index)<installations.size())game=installations[size_t(index)];}
   else game=text(gameEdit);
   return 0;
  }
  if(event!=BN_CLICKED)return 0;
  if(id==1){
   if(page==Modules){token=text(keyEdit);page=Folder;}
   else if(page==Settings)page=Modules;
   else if(page==Review)page=hasSettings()?Settings:Modules;
   setStatus(L"");render();
  }else if(id==2){
   if(page==Folder)start("check");
   else if(page==Modules){token=text(keyEdit);if(selection.installAllowed())start("preview");}
   else if(page==Settings){page=Review;setStatus(L"");render();}
   else if(page==Review)start("install");
   else if(page==Complete)DestroyWindow(hwnd);
  }else if(id==3)DestroyWindow(hwnd);
  else if(id==11)browse();
  else if(id==30){bool full=SendMessageW(fullCheck,BM_GETCHECK,0,0)==BST_CHECKED;for(const auto& c:catalog)if(!c.additional)selection.set(c.id,full);updateChecks();setStatus(L"");}
  else if(id==70||id==71){resetSettings=id==71;fillSettings();}
  else if(id==52)ShellExecuteW(hwnd,L"open",keyUrl,nullptr,nullptr,SW_SHOWNORMAL);
  else if(id==53)start("validate");
  else if(id>=100&&id<100+int(catalog.size())){auto index=size_t(id-100);selection.set(catalog[index].id,SendMessageW(checks[index],BM_GETCHECK,0,0)==BST_CHECKED);updateChecks();setStatus(L"");}
  return 0;
 }
 case JobDone:{
  std::unique_ptr<Job> job(reinterpret_cast<Job*>(lp));busy=false;
  if(job->mode=="discover"){
   discovered=true;installations.clear();
   if(job->ok){
    size_t begin=0;
    while(begin<job->result.size()){auto end=job->result.find(L'\n',begin);if(end==std::wstring::npos)end=job->result.size();if(end>begin)installations.emplace_back(job->result.substr(begin,end-begin));begin=end+1;}
   }
   if(game.empty()&&installations.size()==1)game=installations.front();
   setStatus(!job->ok?L"Browse to your GTA IV folder.":installations.size()>1&&game.empty()?L"Choose a game folder.":L"");
  }else if(job->mode=="validate"){
   validKey=job->ok;selection.authorize(validKey);setStatus(job->ok?L"":job->result);
  }else if(job->mode=="preview"&&job->ok){
   settings=settingsPreview(job->result);if(!hasSettings())resetSettings=false;
   page=hasSettings()?Settings:Review;
   setStatus(L"");
  }else if(job->ok){
   page=job->mode=="check"?Modules:Complete;
   setStatus(L"");
  }else{
   if(job->mode=="install")page=Review;
   setStatus(job->result);MessageBoxW(hwnd,job->result.c_str(),L"Liberty Patrol Setup",MB_OK|MB_ICONWARNING);
  }
  render();return 0;
 }
 case WM_CTLCOLORSTATIC:{
  auto dc=reinterpret_cast<HDC>(wp);auto control=reinterpret_cast<HWND>(lp);
  SetBkMode(dc,TRANSPARENT);SetTextColor(dc,GetSysColor(COLOR_WINDOWTEXT));
  return reinterpret_cast<LRESULT>(GetSysColorBrush(control==headingControl?COLOR_WINDOW:COLOR_BTNFACE));
 }
 case WM_ERASEBKGND:{
  auto dc=reinterpret_cast<HDC>(wp);RECT bounds;GetClientRect(hwnd,&bounds);
  FillRect(dc,&bounds,GetSysColorBrush(COLOR_BTNFACE));
  RECT header{0,0,bounds.right,pixel(56)};FillRect(dc,&header,GetSysColorBrush(COLOR_WINDOW));
  for(int y:{56,pageHeight-56}){RECT line{0,pixel(y),bounds.right,pixel(y+1)};FillRect(dc,&line,GetSysColorBrush(COLOR_3DSHADOW));}
  return 1;
 }
 case WM_CLOSE:
  if(busy){MessageBoxW(hwnd,L"Wait for setup to finish.",L"Liberty Patrol Setup",MB_OK);return 0;}DestroyWindow(hwnd);return 0;
 case WM_DESTROY:PostQuitMessage(0);return 0;
 }return DefWindowProcW(hwnd,message,wp,lp);
}
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,LPWSTR,int show){
 SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
 SetProcessDPIAware();CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
 auto dc=GetDC(nullptr);dpi=GetDeviceCaps(dc,LOGPIXELSX);ReleaseDC(nullptr,dc);
 INITCOMMONCONTROLSEX common{sizeof(common),ICC_PROGRESS_CLASS|ICC_LISTVIEW_CLASSES};InitCommonControlsEx(&common);
 std::array<wchar_t,32768> path{};GetModuleFileNameW(nullptr,path.data(),DWORD(path.size()));base=fs::path(path.data()).parent_path();
 NONCLIENTMETRICSW metrics{};metrics.cbSize=sizeof(metrics);SystemParametersInfoW(SPI_GETNONCLIENTMETRICS,sizeof(metrics),&metrics,0);
 font=CreateFontIndirectW(&metrics.lfMessageFont);
 metrics.lfMessageFont.lfWeight=FW_BOLD;metrics.lfMessageFont.lfHeight=-pixel(18);titleFont=CreateFontIndirectW(&metrics.lfMessageFont);
 for(const auto& c:catalog)if(!c.additional)selection.set(c.id,true);
 WNDCLASSW cls{};cls.lpfnWndProc=procedure;cls.hInstance=instance;cls.hCursor=LoadCursorW(nullptr,IDC_ARROW);cls.hbrBackground=GetSysColorBrush(COLOR_BTNFACE);cls.lpszClassName=L"LibertyPatrolSetup";RegisterClassW(&cls);
 RECT rectangle{0,0,pixel(680),pixel(534)};AdjustWindowRect(&rectangle,WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,FALSE);
 auto hwnd=CreateWindowExW(0,cls.lpszClassName,L"Liberty Patrol Setup",WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX|WS_CLIPCHILDREN,(GetSystemMetrics(SM_CXSCREEN)-(rectangle.right-rectangle.left))/2,(GetSystemMetrics(SM_CYSCREEN)-(rectangle.bottom-rectangle.top))/2,rectangle.right-rectangle.left,rectangle.bottom-rectangle.top,nullptr,nullptr,instance,nullptr);
 if(!hwnd)return 1;
 ShowWindow(hwnd,show);UpdateWindow(hwnd);
 MSG message{};while(GetMessageW(&message,nullptr,0,0)>0){
  if(message.message==WM_KEYDOWN&&message.wParam==VK_ESCAPE){
   SendMessageW(hwnd,WM_CLOSE,0,0);
   continue;
  }
  if(!IsDialogMessageW(hwnd,&message)){TranslateMessage(&message);DispatchMessageW(&message);}
 }
 DeleteObject(font);DeleteObject(titleFont);CoUninitialize();return 0;
}
