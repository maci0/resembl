; ---- 100038B4 ----
?_0293:
    mov eax, dword [esi+50H]
    test eax, eax
    jz ?_0294
    push eax
    call ?_3158
    add esp, 4
?_0294: mov eax, dword [esi+1CH]
    test eax, eax
    jz ?_0297
    mov al, byte [esi+5CH]
    cmp al, 119
    jnz ?_0295
    push esi
    call ?_0058
    jmp ?_0296
?_0295: cmp al, 114
    jnz ?_0297
    push esi
    call ?_0527
?_0296: add esp, 4
    mov edi, eax
?_0297: mov eax, dword [esi+40H]
    test eax, eax
    jz ?_0298
    push eax
    call ?_3029
    add esp, 4
    test eax, eax
    jz ?_0298
    call ?_3107
    cmp dword [eax], 29
    jz ?_0298
    or edi, 0FFFFFFFFH
?_0298: mov eax, dword [esi+38H]
    test eax, eax
    jge ?_0299
    mov edi, eax
?_0299: mov eax, dword [esi+44H]
    test eax, eax
    jz ?_0300
    push eax
    call ?_3158
    add esp, 4
?_0300: mov eax, dword [esi+48H]
    test eax, eax
    jz ?_0301
    push eax
    call ?_3158
    add esp, 4
?_0301: mov eax, dword [esi+54H]
    test eax, eax
    jz ?_0302
    push eax
    call ?_3158
    add esp, 4
?_0302: push esi
    call ?_3158
    add esp, 4
    mov eax, edi
    pop edi
    pop esi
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
?_0303: push ecx
    mov ecx, dword [esp+0CH]
    push ebx
    push ebp
    mov ebp, dword [esp+10H]
    push esi
    push edi
    test ebp, ebp
    mov esi, ecx
    je ?_0319
    cmp byte [ebp+5CH], 114
    jne ?_0319
    mov eax, dword [ebp+38H]
    cmp eax, -3
    je ?_0318
    cmp eax, -1
    je ?_0318
    cmp eax, 1
    jnz ?_0304
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
?_0304: mov ebx, dword [esp+20H]
    mov dword [esp+10H], ecx
    test ebx, ebx
    mov dword [ebp+0CH], ecx
    mov dword [ebp+10H], ebx
    je ?_0317
?_0305: mov eax, dword [ebp+58H]
    test eax, eax
    mov eax, dword [ebp+4H]
    jne ?_0311
    test eax, eax
    jnz ?_0307
    mov eax, dword [ebp+3CH]
    test eax, eax
    jnz ?_0307
    call ?_3107
    mov dword [eax], 0
    mov eax, dword [ebp+40H]
    mov ecx, dword [ebp+44H]
    push eax
    push 16384
    push 1
    push ecx
    call ?_3143
    add esp, 16
    mov dword [ebp+4H], eax
    test eax, eax
    jnz ?_0306
    mov edx, dword [ebp+40H]
    mov dword [ebp+3CH], 1
    test byte [edx+0CH], 20H
    jne ?_0316
?_0306: mov eax, dword [ebp+44H]
    mov dword [ebp], eax
?_0307: push 0
    push ebp
    call ?_0539
    add esp, 8
    cmp eax, 1
    mov dword [ebp+38H], eax
    jnz ?_0310
    mov ecx, dword [ebp+0CH]
    mov edx, dword [ebp+4CH]
    sub ecx, esi
    push ecx
    push esi
    push edx
    call ?_0011
    mov dword [ebp+4CH], eax
    mov eax, dword [ebp+0CH]
    push ebp
    mov dword [esp+28H], eax
    call ?_0329
    mov ecx, dword [ebp+4CH]
    add esp, 16
    cmp eax, ecx
    jz ?_0308
    mov dword [ebp+38H], -3
    jmp ?_0309
?_0308: push ebp
    call ?_0329
    push ebp
    call ?_0272
    mov eax, dword [ebp+38H]
    add esp, 8
    test eax, eax
    jnz ?_0309
    mov esi, dword [ebp+8H]
    mov edi, dword [ebp+14H]
    push ebp
    call ?_0525
    push 0
    push 0
    push 0
    mov dword [ebp+8H], esi
    mov dword [ebp+14H], edi
    call ?_0011
    add esp, 16
    mov dword [ebp+4CH], eax
?_0309: mov esi, dword [esp+18H]
?_0310: mov eax, dword [ebp+38H]
    test eax, eax
    jne ?_0317
    mov eax, dword [ebp+3CH]
    test eax, eax
    jne ?_0317
    mov eax, dword [ebp+10H]
    test eax, eax
    jne ?_0305
    jmp ?_0317
?_0311: mov ecx, dword [ebp+10H]
    cmp eax, ecx
    jbe ?_0312
    mov eax, ecx
?_0312: test eax, eax
    jbe ?_0313
    mov esi, dword [ebp]
    mov edi, dword [ebp+0CH]
    mov ecx, eax
    mov edx, ecx
    shr ecx, 2
    rep movsd
    mov ecx, edx
    and ecx, 03H
    rep movsb
    mov ecx, dword [esp+1CH]
    mov esi, dword [ebp]
    mov edx, dword [ebp+10H]
    add ecx, eax
    mov dword [esp+10H], ecx
    mov dword [ebp+0CH], ecx
    mov ecx, dword [ebp+4H]
    add esi, eax
    sub edx, eax
    sub ecx, eax
    mov dword [ebp], esi
    mov dword [ebp+10H], edx
    mov dword [ebp+4H], ecx
?_0313: mov eax, dword [ebp+10H]
    test eax, eax
    jbe ?_0314
    mov edx, dword [ebp+40H]
    push edx
    push eax
    mov eax, dword [esp+18H]
    push 1
    push eax
    call ?_3143
    mov ecx, dword [ebp+10H]
    add esp, 16
    sub ecx, eax
    mov dword [ebp+10H], ecx
?_0314: mov esi, dword [ebp+10H]
    mov edx, dword [ebp+8H]
    mov ecx, dword [ebp+14H]
    sub ebx, esi
    add edx, ebx
    add ecx, ebx
    test ebx, ebx
    mov dword [ebp+8H], edx
    mov dword [ebp+14H], ecx
    jnz ?_0315
    mov dword [ebp+3CH], 1
?_0315: pop edi
    pop esi
    mov eax, ebx
    pop ebp
    pop ebx
    pop ecx
    ret
?_0316: mov dword [ebp+38H], -1
?_0317: mov ecx, dword [ebp+0CH]
    mov edx, dword [ebp+4CH]
    sub ecx, esi
    push ecx
    push esi
    push edx
    call ?_0011
    mov ecx, dword [ebp+10H]
    add esp, 12
    mov dword [ebp+4CH], eax
    mov eax, ebx
    pop edi
    pop esi
    pop ebp
    sub eax, ecx
    pop ebx
    pop ecx
    ret
?_0318: pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    pop ecx
    ret
