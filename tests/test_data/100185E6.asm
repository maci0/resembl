; ---- 100185E6 ----
?_2828:
    mov ax, word [ebx]
    mov word [esp+14H], ax
    mov ax, word [ebp+50H]
    cmp ax, word [ebx+50H]
    jz ?_2829
    mov word [ebx+50H], ax
?_2829: push ebp
    call ?_1237
    mov al, byte [ebp+2H]
    mov dx, word [ebp]
    mov ecx, 135
    mov esi, ebx
    lea edi, [esp+28H]
    rep movsd
    mov ecx, dword [ebp+4H]
    mov byte [esp+2AH], al
    xor eax, eax
    mov dword [esp+2CH], ecx
    mov al, byte [ebx+164H]
    mov cl, byte [ebp+0DH]
    mov word [esp+28H], dx
    mov edx, dword [ebp+170H]
    push eax
    mov byte [esp+39H], cl
    mov dword [esp+19CH], edx
    call ?_2778
    mov esi, eax
    add esp, 8
    test esi, esi
    jz ?_2831
    push ebp
    call ?_2821
    add esp, 4
    mov dword [esp+20H], eax
    test eax, eax
    jz ?_2832
    xor ecx, ecx
    push esi
    mov cx, word [ebp]
    push ecx
    call ?_2775
    mov edi, eax
    add esp, 8
    test edi, edi
    jz ?_2832
    xor edx, edx
    mov dl, byte [ebx+164H]
    push edx
    call ?_2798
    mov edx, eax
    push edi
    mov dword [esp+18H], edx
    call ?_2798
    mov ecx, dword [esp+18H]
    add esp, 8
    cmp eax, ecx
    jge ?_2830
    mov eax, dword [esp+20H]
    mov dl, byte [ebx+164H]
    mov byte [eax+esi+74H], dl
    jmp ?_2832
?_2830: mov cl, byte [ebp+164H]
    mov byte [esp+188H], cl
    jmp ?_2832
?_2831: mov dl, byte [ebp+164H]
    mov byte [esp+188H], dl
?_2832: mov eax, dword [ebx+4H]
    mov esi, ebp
    mov ebp, dword [esp+1CH]
    mov ecx, 135
    lea edi, [esp+240H]
    and ebp, 0FFFFH
    rep movsd
    mov cx, word [ebx]
    mov dword [esp+244H], eax
    lea eax, [ebp+ebp*2]
    mov word [esp+240H], cx
    mov ecx, 135
    lea esi, [esp+24H]
    lea eax, [eax+eax*4]
    mov byte [esp+242H], 9
    lea ebx, [eax+eax*8]
    mov eax, dword [esp+14H]
    and eax, 0FFFFH
    shl ebx, 2
    lea eax, [eax+eax*2]
    lea edi, [?_5632+ebx]
    lea eax, [eax+eax*4]
    rep movsd
    lea eax, [eax+eax*8]
    mov ecx, 135
    shl eax, 2
    lea esi, [esp+240H]
    lea edi, [?_5632+eax]
    rep movsd
    mov ecx, dword [?_5650+ebx]
    test ecx, ecx
    jz ?_2834
?_2833: mov edx, dword [?_5634+ebx]
    mov dword [ecx+6H], edx
    mov ecx, dword [ecx+3FH]
    test ecx, ecx
    jnz ?_2833
?_2834: mov ecx, dword [?_5650+eax]
    test ecx, ecx
    jz ?_2836
?_2835: mov edx, dword [?_5634+eax]
    mov dword [ecx+6H], edx
    mov ecx, dword [ecx+3FH]
    test ecx, ecx
    jnz ?_2835
?_2836: mov edi, ?_5643
    mov dword [esp+10H], 768
?_2837: mov eax, edi
    mov esi, 8
?_2838: mov ecx, dword [eax]
    mov edx, dword [esp+460H]
    cmp ecx, edx
    jnz ?_2839
    mov ecx, dword [esp+464H]
    mov dword [eax], ecx
    jmp ?_2840
?_2839: cmp ecx, dword [esp+464H]
    jnz ?_2840
    mov dword [eax], edx
?_2840: add eax, 4
    dec esi
    jnz ?_2838
    mov eax, dword [esp+10H]
    add edi, 540
    dec eax
    mov dword [esp+10H], eax
    jnz ?_2837
    mov esi, dword [esp+3B8H]
    test esi, esi
    jz ?_2843
?_2841: mov ax, word [esi]
    test ax, ax
    jz ?_2842
    mov ecx, dword [?_5693]
    and eax, 0FFFFH
    mov edx, eax
    shl edx, 6
    add ecx, edx
    cmp byte [eax+ecx], 9
    jnz ?_2842
    mov edx, dword [esi+0EH]
    push edx
    push eax
    mov eax, dword [esp+30H]
    push eax
    call ?_2564
    add esp, 12
?_2842: mov esi, dword [esi+3FH]
    test esi, esi
    jnz ?_2841
?_2843: mov edx, dword [esp+240H]
    mov ecx, dword [esp+18H]
    and edx, 0FFFFH
    mov dword [?_5652+ebx], ecx
    push 0
    mov dword [?_5651+ebx], 4
    push edx
    mov dword [?_5653+ebx], 0
    call ?_2757
    add esp, 8
    mov eax, ebp
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1100
    ret
