; ---- 10019ED0 ----
?_3002:
    sub esp, 32
    push ebx
    mov ecx, dword [?_5693]
    push ebp
    push esi
    push edi
    mov edi, dword [esp+38H]
    mov eax, edi
    xor ebp, ebp
    shl eax, 6
    add ecx, eax
    mov eax, edi
    add eax, ecx
    xor esi, esi
    mov dword [esp+10H], 8
    mov dword [esp+14H], 12
    mov al, byte [eax]
    mov dword [esp+18H], 18
    cmp al, 9
    mov dword [esp+1CH], 25
    mov dword [esp+20H], 34
    mov dword [esp+24H], 32
    mov dword [esp+28H], 39
    mov dword [esp+2CH], ebp
    jnz ?_3003
    mov eax, dword [esp+3CH]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 32
    ret
