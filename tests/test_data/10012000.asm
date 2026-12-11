; ---- 10012000 ----
?_2066:
    push ecx
    mov eax, dword [esp+0CH]
    push ebx
    push ebp
    push esi
    push edi
    push eax
    call ?_1936
    mov ebx, eax
    add esp, 4
    test ebx, ebx
    mov dword [esp+10H], ebx
    jnz ?_2067
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
