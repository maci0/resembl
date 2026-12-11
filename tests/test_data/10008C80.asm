; ---- 10008C80 ----
?_0899:
    push ebp
    push esi
    push edi
    mov edi, dword [esp+10H]
    xor ebp, ebp
    test edi, edi
    jnz ?_0900
    pop edi
    pop esi
    mov eax, 4294967194
    pop ebp
    ret
