; ---- 1000B8E9 ----
?_1231:
    mov eax, dword [edi+4H]
    push eax
    call ?_2817
    mov ebp, eax
    add esp, 4
    test ebp, ebp
    jnz ?_1232
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
