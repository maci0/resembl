; ---- 1000B920 ----
?_1234:
    lea ecx, [ecx+ecx*2]
    lea esi, [?_5700+ecx*8]
    test esi, esi
    jnz ?_1235
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
