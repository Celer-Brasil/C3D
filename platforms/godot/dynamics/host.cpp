// Mesma assinatura do CLRN. N-API expõe a implementação C++ ao teste do ZIP.
#include <node_api.h>
#include <stdint.h>

extern "C" uint32_t core_world(void*, int32_t, int32_t);
static napi_value command(napi_env env, napi_callback_info info) {
    size_t argc=2;
    napi_value args[2],result;
    int32_t op,value;
    if (napi_get_cb_info(env,info,&argc,args,nullptr,nullptr)!=napi_ok || argc!=2 ||
        napi_get_value_int32(env,args[0],&op)!=napi_ok || napi_get_value_int32(env,args[1],&value)!=napi_ok) {
        napi_throw_type_error(env,nullptr,"Esperados comando e valor inteiros");
        return nullptr;
    }
    alignas(16) static uint32_t scratch[1024];
    if(op==109) {
        auto bytes=core_world(scratch,op,value);
        if(bytes>sizeof(scratch)-64) napi_throw_range_error(env,nullptr,"Invalid frame");
        else napi_create_buffer_copy(env,bytes,scratch+16,nullptr,&result);
    } else napi_create_uint32(env,core_world(scratch,op,value),&result);
    return result;
}
NAPI_MODULE_INIT() {
    (void)exports;
    napi_value fn;
    napi_create_function(env,"command",NAPI_AUTO_LENGTH,command,nullptr,&fn);
    return fn;
}
