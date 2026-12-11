; ---- 10011BF0 ----
?_2043:
    sub esp, 16
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+20H]
    push edi
    mov eax, dword [esi+15H]
    cmp eax, 27
    jz ?_2044
    cmp eax, 28
    jz ?_2044
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967290
    pop ebx
    add esp, 16
    ret
