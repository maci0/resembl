; ---- 10001860 ----
?_0054:
    mov eax, dword [esp+4H]
    mov ecx, dword [esp+8H]
    push esi
    push edi
    mov esi, dword [eax+8H]
    mov edi, dword [eax+14H]
    mov edx, ecx
    shr edx, 8
    mov byte [esi+edi], dl
    mov edx, dword [eax+14H]
    mov esi, dword [eax+8H]
    inc edx
    mov dword [eax+14H], edx
    pop edi
    mov byte [esi+edx], cl
    mov ecx, dword [eax+14H]
    inc ecx
    pop esi
    mov dword [eax+14H], ecx
    ret
    nop
