; ---- 10001890 ----
?_0055:
    mov eax, dword [esp+4H]
    push esi
    mov esi, dword [eax+1CH]
    mov ecx, dword [eax+10H]
    mov edx, dword [esi+14H]
    cmp edx, ecx
    jbe ?_0056
    mov edx, ecx
?_0056: test edx, edx
    jz ?_0057
    mov esi, dword [esi+10H]
    mov ecx, edx
    push ebx
    mov ebx, ecx
    push edi
    mov edi, dword [eax+0CH]
    shr ecx, 2
    rep movsd
    mov ecx, ebx
    and ecx, 03H
    rep movsb
    mov edi, dword [eax+0CH]
    mov ecx, dword [eax+1CH]
    add edi, edx
    mov dword [eax+0CH], edi
    mov esi, dword [ecx+10H]
    add esi, edx
    mov dword [ecx+10H], esi
    mov ebx, dword [eax+14H]
    mov edi, dword [eax+10H]
    mov ecx, dword [eax+1CH]
    add ebx, edx
    sub edi, edx
    mov dword [eax+14H], ebx
    mov dword [eax+10H], edi
    mov esi, dword [ecx+14H]
    pop edi
    sub esi, edx
    pop ebx
    mov dword [ecx+14H], esi
    mov eax, dword [eax+1CH]
    mov ecx, dword [eax+14H]
    test ecx, ecx
    jnz ?_0057
    mov ecx, dword [eax+8H]
    mov dword [eax+10H], ecx
?_0057: pop esi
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
