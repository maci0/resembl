; ---- 100162A0 ----
?_2462:
    mov dl, byte [?_5540]
    push ebp
    push esi
    push edi
    test dl, dl
    jz ?_2463
    mov dl, byte [?_5543]
    mov byte [?_5540], 0
    test dl, dl
    jz ?_2463
    mov edx, dword [eax+14H]
    test edx, edx
    jz ?_2463
    mov edi, dword [?_5670]
    mov dword [?_5689+edi*4], edx
    inc edi
    mov dword [?_5670], edi
    jmp ?_2464
?_2463: mov edi, dword [?_5670]
?_2464: mov edx, dword [?_5541]
    mov esi, dword [?_5539]
    cmp edx, esi
    jge ?_2481
    mov bp, word [?_5389]
?_2465: test eax, eax
    je ?_2481
    test cl, cl
    jne ?_2481
    cmp word [eax], 0
    jnz ?_2467
?_2466: add eax, 67
    mov dword [?_5546], eax
    cmp word [eax], 0
    jz ?_2466
?_2467: mov dl, byte [?_5544]
    test dl, dl
    jz ?_2468
    mov cl, 1
?_2468: mov edx, dword [?_5387]
    cmp edx, 32767
    jz ?_2469
    xor ecx, ecx
    mov cx, word [eax]
    cmp ecx, edx
    jnz ?_2471
    mov cl, 1
?_2469: mov edx, dword [?_5388]
    cmp edx, -1
    jz ?_2470
    cmp dword [eax+2H], edx
    jnz ?_2471
    mov cl, 1
?_2470:
    cmp bp, -1
    jz ?_2473
    push eax
    call ?_2960
    mov bp, word [?_5389]
    add esp, 4
    cmp ax, bp
    jnz ?_2472
    mov eax, dword [?_5546]
    mov edi, dword [?_5670]
    mov cl, 1
    jmp ?_2473
?_2471: xor cl, cl
    jmp ?_2474
?_2472: mov eax, dword [?_5546]
    mov edi, dword [?_5670]
    xor cl, cl
    jmp ?_2474
?_2473: cmp byte [?_5390], -1
    jz ?_2474
    mov esi, dword [?_5693]
    xor ecx, ecx
    mov cx, word [eax]
    mov edx, ecx
    shl edx, 6
    add esi, edx
    mov dl, byte [?_5390]
    cmp byte [ecx+esi], dl
    sete cl
?_2474: mov dl, byte [?_5542]
    test dl, dl
    jz ?_2476
    test cl, cl
    jz ?_2475
    mov ebx, eax
?_2475: mov edx, dword [?_5541]
    add eax, 67
    inc edx
    mov dword [?_5546], eax
    mov dword [?_5541], edx
    jmp ?_2480
?_2476: test cl, cl
    jz ?_2477
    mov ebx, eax
?_2477: mov eax, dword [eax+3FH]
    test eax, eax
    mov dword [?_5546], eax
    jz ?_2478
    mov esi, dword [eax+14H]
    test esi, esi
    jz ?_2480
    mov dl, byte [?_5543]
    test dl, dl
    jz ?_2480
    mov dword [?_5689+edi*4], esi
    jmp ?_2479
?_2478: mov dl, byte [?_5543]
    test dl, dl
    jz ?_2480
    test edi, edi
    jz ?_2480
    mov eax, dword [?_5688+edi*4]
    dec edi
    mov dword [?_5670], edi
    mov dword [?_5546], eax
    mov edx, dword [eax+14H]
    test edx, edx
    jz ?_2480
    mov dword [?_5689+edi*4], edx
?_2479: inc edi
    mov dword [?_5670], edi
?_2480: mov edx, dword [?_5539]
    mov esi, dword [?_5541]
    cmp esi, edx
    jl ?_2465
?_2481: pop edi
    pop esi
    mov eax, ebx
    pop ebp
    pop ebx
    ret
