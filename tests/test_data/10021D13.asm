; ---- 10021D13 ----
?_4527:
    push ebp
    mov ebp, esp
    sub esp, 24
    push ebx
    push esi
    push edi
    push 25
    call ?_3610
    push dword [ebp+8H]
    call ?_4549
    mov ebx, eax
    pop ecx
    cmp ebx, dword [?_5791]
    pop ecx
    mov dword [ebp+8H], ebx
    jnz ?_4529
?_4528: xor esi, esi
    jmp ?_4548
?_4529: test ebx, ebx
    je ?_4545
    xor edx, edx
    mov eax, ?_5501
?_4530: cmp dword [eax], ebx
    jz ?_4533
    add eax, 48
    inc edx
    cmp eax, ?_5504
    jl ?_4530
    lea eax, [ebp-18H]
    push eax
    push ebx
    call near [imp_GetCPInfo]
    push 1
    pop esi
    cmp eax, esi
    jne ?_4544
    push 64
    and dword [?_5797], 00H
    pop ecx
    xor eax, eax
    mov edi, ?_5795
    cmp dword [ebp-18H], esi
    rep stosd
    stosb
    mov dword [?_5791], ebx
    jbe ?_4542
    cmp byte [ebp-12H], 0
    je ?_4540
    lea ecx, [ebp-11H]
?_4531: mov dl, byte [ecx]
    test dl, dl
    je ?_4540
    movzx eax, byte [ecx-1H]
    movzx edx, dl
?_4532: cmp eax, edx
    ja ?_4539
    or byte [?_5796+eax], 04H
    inc eax
    jmp ?_4532
?_4533: and dword [ebp-4H], 00H
    push 64
    pop ecx
    xor eax, eax
    mov edi, ?_5795
    lea esi, [edx+edx*2]
    rep stosd
    shl esi, 4
    stosb
    lea ebx, [?_5503+esi]
?_4534: cmp byte [ebx], 0
    mov ecx, ebx
    jz ?_4538
?_4535: mov dl, byte [ecx+1H]
    test dl, dl
    jz ?_4538
    movzx eax, byte [ecx]
    movzx edi, dl
    cmp eax, edi
    ja ?_4537
    mov edx, dword [ebp-4H]
    mov dl, byte [?_5500+edx]
?_4536: or byte [?_5796+eax], dl
    inc eax
    cmp eax, edi
    jbe ?_4536
?_4537: inc ecx
    inc ecx
    cmp byte [ecx], 0
    jnz ?_4535
?_4538: inc dword [ebp-4H]
    add ebx, 8
    cmp dword [ebp-4H], 4
    jc ?_4534
    mov eax, dword [ebp+8H]
    mov dword [?_5793], 1
    push eax
    mov dword [?_5791], eax
    call ?_4553
    lea esi, [?_5502+esi]
    mov edi, ?_5792
    movsd
    movsd
    pop ecx
    mov dword [?_5797], eax
    movsd
    jmp ?_4546
?_4539: inc ecx
    inc ecx
    cmp byte [ecx-1H], 0
    jne ?_4531
?_4540: mov eax, esi
?_4541: or byte [?_5796+eax], 08H
    inc eax
    cmp eax, 255
    jc ?_4541
    push ebx
    call ?_4553
    pop ecx
    mov dword [?_5797], eax
    mov dword [?_5793], esi
    jmp ?_4543
?_4542: and dword [?_5793], 00H
?_4543: xor eax, eax
    mov edi, ?_5792
    stosd
    stosd
    stosd
    jmp ?_4546
?_4544: cmp dword [?_5621], 0
    jz ?_4547
?_4545: call ?_4558
?_4546: call ?_4559
    jmp ?_4528
?_4547: or esi, 0FFFFFFFFH
?_4548: push 25
    call ?_3615
    pop ecx
    mov eax, esi
    pop edi
    pop esi
    pop ebx
    leave
    ret
