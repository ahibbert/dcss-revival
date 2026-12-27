#pragma once
#if defined(__APPLE__)
#include <TargetConditionals.h>
#endif
#if defined(__APPLE__) && TARGET_OS_IOS
extern "C" void RevivalCloudSyncSaves(const char *trigger);
#else
inline void RevivalCloudSyncSaves(const char *) {}
#endif
