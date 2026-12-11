; ---- 10005720 ----
?_0525:
    mov eax, dword [esp+4H]
    xor edx, edx
    cmp eax, edx
    jz ?_0526
    mov ecx, dword [eax+1CH]
    cmp ecx, edx
    jz ?_0526
    push esi
    mov dword [eax+14H], edx
    mov dword [eax+8H], edx
    mov dword [eax+18H], edx
    mov esi, dword [ecx+0CH]
    push edx
    neg esi
    sbb esi, esi
    push eax
    and esi, 07H
    mov dword [ecx], esi
    mov eax, dword [eax+1CH]
    mov ecx, dword [eax+14H]
    push ecx
    call ?_0336
    add esp, 12
    xor eax, eax
    pop esi
    ret
