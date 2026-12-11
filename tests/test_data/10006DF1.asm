; ---- 10006DF1 ----
?_0704:
    mov ecx, dword [eax]
    add edx, 4
    inc ecx
    add esi, -4
    mov dword [eax], ecx
    mov dword [edx-4H], eax
    mov dword [ebp+0CH], edx
    mov dword [ebp+8H], esi
    mov edi, dword [ebp+0CH]
    mov ebx, dword [ebp+8H]
    xor eax, eax
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_0705
    rep stosb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep stosd
?_0705: add ecx, ebx
    rep stosb
    pop edi
    pop esi
    mov eax, edx
    pop ebx
    pop ebp
    ret
    nop
    nop
?_0706: mov edx, dword [esp+8H]
    push esi
    lea ecx, [edx-4H]
    test ecx, ecx
    jz ?_0710
    mov eax, dword [ecx]
    test eax, eax
    jz ?_0710
    lea esi, [eax+10H]
    cmp edx, esi
    jc ?_0710
    mov esi, dword [eax+8H]
    imul esi, dword [eax+4H]
    lea esi, [esi+eax+10H]
    cmp edx, esi
    jnc ?_0710
    mov dword [ecx], 0
    mov ecx, dword [eax]
    dec ecx
    mov dword [eax], ecx
    jnz ?_0711
    mov ecx, dword [esp+8H]
    mov edx, dword [ecx]
    cmp eax, edx
    jnz ?_0707
    mov edx, dword [eax+0CH]
    push eax
    mov dword [ecx], edx
    call ?_0663
    add esp, 4
    pop esi
    ret
?_0707: mov ecx, dword [edx+0CH]
    cmp ecx, eax
    jz ?_0709
?_0708: mov edx, ecx
    mov ecx, dword [edx+0CH]
    cmp ecx, eax
    jnz ?_0708
?_0709: mov ecx, dword [eax+0CH]
    push eax
    mov dword [edx+0CH], ecx
    call ?_0663
    add esp, 4
    pop esi
    ret
?_0710: push ?_5159
    push 633
    push ?_5141
    call ?_0258
    add esp, 12
?_0711: pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
