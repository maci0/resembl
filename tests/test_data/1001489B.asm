; ---- 1001489B ----
?_2257:
    mov ebp, dword [esp+138H]
    mov eax, ?_5761
    lea esi, [ebp+14H]
    mov dword [esi+4H], edi
?_2258: mov ecx, dword [eax]
    test cl, 01H
    jz ?_2259
    test ch, 02H
    jz ?_2259
    cmp eax, ebx
    jz ?_2259
    mov ecx, dword [eax+264218H]
    mov edx, dword [esi+0CH]
    cmp ecx, edx
    jz ?_2260
?_2259: add eax, 2507364
    cmp eax, ?_5770
    jl ?_2258
    jmp ?_2265
?_2260: mov dword [esp+10H], edi
    mov dword [esp+14H], edi
    mov dword [esp+18H], edi
    mov dword [esp+1CH], edi
    mov dword [esp+20H], edi
    mov dword [esp+24H], edi
    mov dword [esp+28H], edi
    mov dword [esp+2CH], edi
    lea edx, [esp+10H]
    mov eax, ?_5761
?_2261: mov ecx, dword [eax]
    test cl, 01H
    jz ?_2262
    test ch, 02H
    jz ?_2262
    cmp eax, ebx
    jz ?_2262
    mov ecx, dword [eax+264218H]
    cmp ecx, edi
    jl ?_2262
    cmp ecx, 8
    jge ?_2262
    mov dword [edx], 1
?_2262: add eax, 2507364
    add edx, 4
    cmp eax, ?_5770
    jl ?_2261
    xor eax, eax
    lea ecx, [esp+10H]
?_2263: cmp dword [ecx], edi
    jz ?_2264
    inc eax
    add ecx, 4
    cmp eax, 8
    jl ?_2263
    jmp ?_2265
?_2264: mov dword [esi+0CH], eax
?_2265: mov edx, dword [ebx]
    lea eax, [esp+30H]
    push edx
    push ?_5365
    push eax
    call ?_3039
    lea ecx, [esp+3CH]
    push 1
    push ecx
    push 733
    push ?_5358
    call ?_0267
    lea edi, [ebx+26420CH]
    mov ecx, 21
    rep movsd
    mov edx, dword [ebx]
    lea eax, [esp+4CH]
    movsw
    push edx
    push ?_5364
    push eax
    movsb
    call ?_3039
    lea ecx, [esp+58H]
    push 1
    push ecx
    push 738
    push ?_5358
    call ?_0267
    mov edi, dword [ebx]
    lea edx, [esp+68H]
    and edi, 0FFFFDFFFH
    mov eax, edi
    mov dword [ebx], edi
    push eax
    push ?_5363
    push edx
    call ?_3039
    add esp, 68
    lea eax, [esp+30H]
    push 1
    push eax
    push 743
    push ?_5358
    call ?_0267
    add esp, 16
    mov esi, ?_5761
?_2266: mov eax, dword [esi]
    test al, 01H
    jz ?_2267
    test ah, 02H
    jz ?_2267
    push ebp
    push esi
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_2255
?_2267: add esi, 2507364
    cmp esi, ?_5770
    jl ?_2266
    mov ecx, dword [ebx]
    lea edx, [esp+30H]
    push ecx
    push ?_5362
    push edx
    call ?_3039
    lea eax, [esp+3CH]
    push 1
    push eax
    push 751
    push ?_5358
    call ?_0267
    add esp, 28
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 288
    ret
    nop
    nop
?_2268: push esi
    mov esi, dword [esp+8H]
    push edi
    mov eax, dword [esi]
    test ah, 60H
    jz ?_2269
    push 1
    push ?_5359
    push 764
    push ?_5358
    call ?_0267
    mov eax, dword [esp+20H]
    push eax
    push esi
    mov byte [eax], 2
    call ?_1110
    add esp, 24
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    dec eax
    pop esi
    ret
