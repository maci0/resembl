; ---- 1000B8D4 ----
?_1230:
    lea edx, [ecx+ecx*2]
    lea edi, [?_5700+edx*8]
    test edi, edi
    jnz ?_1231
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
