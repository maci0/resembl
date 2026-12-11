; ---- 10019C60 ----
?_2973:
    push edi
    mov edi, dword [esp+8H]
    xor eax, eax
    test edi, edi
    jnz ?_2974
    pop edi
    ret
