; ---- 10001D0E ----
?_0096:
    sub eax, ebx
    mov dword [ebp+4H], eax
    mov eax, dword [ebp+1CH]
    mov ecx, dword [eax+18H]
    test ecx, ecx
    jnz ?_0097
    mov ecx, dword [ebp]
    mov edx, dword [ebp+30H]
    push ebx
    push ecx
    push edx
    call ?_0001
    add esp, 12
    mov dword [ebp+30H], eax
?_0097: mov ecx, ebx
    push esi
    mov esi, dword [ebp]
    mov eax, ecx
    push edi
    mov edi, dword [esp+18H]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    mov ecx, dword [ebp]
    mov eax, dword [ebp+8H]
    add ecx, ebx
    add eax, ebx
    pop edi
    mov dword [ebp], ecx
    mov dword [ebp+8H], eax
    pop esi
    mov eax, ebx
    pop ebp
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
