; ---- 10008C96 ----
?_0900:
    mov esi, dword [edi+7CH]
    test esi, esi
    jnz ?_0901
    pop edi
    pop esi
    mov eax, 4294967194
    pop ebp
    ret
