; ---- 1001A758 ----
?_3098:
    push esi
    mov esi, dword [esp+8H]
?_3099: cmp esi, dword [esp+0CH]
    jnc ?_3101
    mov eax, dword [esi]
    test eax, eax
    jz ?_3100
    call eax
?_3100: add esi, 4
    jmp ?_3099
