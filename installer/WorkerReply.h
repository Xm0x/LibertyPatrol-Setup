#pragma once
#include <algorithm>
#include <string>
#include <string_view>
namespace lp::setup {
struct WorkerReply { bool ok; std::string_view message; };
// The returned view borrows output until the caller copies its message.
inline WorkerReply workerReply(std::string& output) {
 std::erase(output,'\r');
 auto marker=output.rfind("\nLPSETUP OK\n");
 if(marker!=std::string::npos)return {true,std::string_view(output).substr(marker+12)};
 marker=output.rfind("\nLPSETUP ERROR\n");
 if(marker!=std::string::npos)return {false,std::string_view(output).substr(marker+15)};
 return {false,"Setup worker stopped without a result. The SDK may be unavailable; check its prerequisites."};
}
}
