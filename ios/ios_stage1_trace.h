#pragma once

// Build-8-only startup tracing; disabled builds compile all call sites away.
#ifdef REVIVAL_STAGE1_TRACE
extern "C" void RevivalStage1Trace(const char *marker);
#define REVIVAL_STAGE1_MARK(text) RevivalStage1Trace(text)
#else
#define REVIVAL_STAGE1_MARK(text) ((void)0)
#endif
