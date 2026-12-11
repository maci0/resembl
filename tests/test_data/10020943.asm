; ---- 10020943 ----
?_4290:
    push ebp
    mov ebp, esp
    push ecx
    push ecx
    push ebx
    push esi
    push edi
    push 12
    pop edi
    xor ebx, ebx
    push edi
    mov dword [ebp-8H], ebx
    call ?_3610
    or dword [?_5491], 0FFFFFFFFH
    or dword [?_5488], 0FFFFFFFFH
    mov dword [?_5595], ebx
    mov dword [esp], ?_4994
    call ?_4605
    mov esi, eax
    pop ecx
    cmp esi, ebx
    jne ?_4296
    push edi
    call ?_3615
    mov dword [esp], ?_5596
    call near [imp_GetTimeZoneInformation]
    cmp eax, -1
    je ?_4309
    mov eax, dword [?_5596]
    mov ecx, dword [?_5606]
    imul eax, eax, 60
    cmp word [?_5599], bx
    push 1
    pop edx
    mov dword [?_5481], eax
    mov dword [?_5595], edx
    jz ?_4291
    mov esi, ecx
    imul esi, esi, 60
    add eax, esi
    mov dword [?_5481], eax
?_4291: cmp word [?_5609], bx
    jz ?_4292
    mov eax, dword [?_5616]
    cmp eax, ebx
    jz ?_4292
    sub eax, ecx
    mov dword [?_5482], edx
    imul eax, eax, 60
    mov dword [?_5483], eax
    jmp ?_4293
?_4292: mov dword [?_5482], ebx
    mov dword [?_5483], ebx
?_4293: lea eax, [ebp-4H]
    mov esi, dword [imp_WideCharToMultiByte]
    push eax
    push ebx
    push 63
    mov edi, 544
    push dword [?_5486]
    push -1
    push ?_5597
    push edi
    push dword [?_5590]
    call esi
    test eax, eax
    jz ?_4294
    cmp dword [ebp-4H], ebx
    jnz ?_4294
    mov eax, dword [?_5486]
    and byte [eax+3FH], 00H
    jmp ?_4295
?_4294: mov eax, dword [?_5486]
    and byte [eax], 00H
?_4295: lea eax, [ebp-4H]
    push eax
    push ebx
    push 63
    push dword [?_5487]
    push -1
    push ?_5607
    push edi
    push dword [?_5590]
    call esi
    test eax, eax
    je ?_4307
    cmp dword [ebp-4H], ebx
    jne ?_4307
    mov eax, dword [?_5487]
    and byte [eax+3FH], 00H
    jmp ?_4309
?_4296: cmp byte [esi], 0
    je ?_4308
    mov eax, dword [?_5617]
    cmp eax, ebx
    jz ?_4297
    push eax
    push esi
    call ?_4501
    pop ecx
    test eax, eax
    pop ecx
    je ?_4308
?_4297: push dword [?_5617]
    call ?_3158
    push esi
    call ?_3393
    inc eax
    push eax
    call ?_3109
    add esp, 12
    cmp eax, ebx
    mov dword [?_5617], eax
    je ?_4308
    push esi
    push eax
    call ?_4074
    push edi
    call ?_3615
    push 3
    push esi
    push dword [?_5486]
    call ?_3188
    mov eax, dword [?_5486]
    add esi, 3
    add esp, 24
    and byte [eax+3H], 00H
    cmp byte [esi], 45
    jnz ?_4298
    mov dword [ebp-8H], 1
    inc esi
?_4298: push esi
    call ?_4593
    pop ecx
    mov bl, 48
    mov ecx, eax
    imul ecx, ecx, 3600
    mov dword [?_5481], ecx
?_4299: mov al, byte [esi]
    cmp al, 43
    jz ?_4300
    cmp al, bl
    jl ?_4301
    cmp al, 57
    jg ?_4301
?_4300: inc esi
    jmp ?_4299
?_4301: cmp byte [esi], 58
    jnz ?_4305
    inc esi
    push esi
    call ?_4593
    imul eax, eax, 60
    pop ecx
    mov ecx, dword [?_5481]
    add ecx, eax
    mov dword [?_5481], ecx
?_4302: mov al, byte [esi]
    cmp al, bl
    jl ?_4303
    cmp al, 57
    jg ?_4303
    inc esi
    jmp ?_4302
?_4303: cmp byte [esi], 58
    jnz ?_4305
    inc esi
    push esi
    call ?_4593
    pop ecx
    mov ecx, dword [?_5481]
    add ecx, eax
    mov dword [?_5481], ecx
?_4304: mov al, byte [esi]
    cmp al, bl
    jl ?_4305
    cmp al, 57
    jg ?_4305
    inc esi
    jmp ?_4304
?_4305: cmp dword [ebp-8H], 0
    jz ?_4306
    neg ecx
    mov dword [?_5481], ecx
?_4306: movsx eax, byte [esi]
    test eax, eax
    mov dword [?_5482], eax
    jz ?_4307
    push 3
    push esi
    push dword [?_5487]
    call ?_3188
    mov eax, dword [?_5487]
    add esp, 12
    and byte [eax+3H], 00H
    jmp ?_4309
?_4307: mov eax, dword [?_5487]
    and byte [eax], 00H
    jmp ?_4309
?_4308: push edi
    call ?_3615
    pop ecx
?_4309: pop edi
    pop esi
    pop ebx
    leave
    ret
