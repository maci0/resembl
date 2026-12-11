; ---- 10023714 ----
?_4864:
    push edi
    mov edi, dword [esp+8H]
    xor ecx, ecx
    test edi, edi
    jnz ?_4865
    xor eax, eax
    pop edi
    ret
