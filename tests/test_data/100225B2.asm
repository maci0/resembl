; ---- 100225B2 ----
?_4629:
    push 4
    pop esi
?_4630: mov bl, byte [edi]
    inc edi
    cmp eax, 11
    ja ?_4680
    jmp near [?_4710+eax*4]
?_4631: cmp bl, 49
    jl ?_4633
    cmp bl, 57
    jg ?_4633
?_4632: push 3
    jmp ?_4672
?_4633: cmp bl, byte [?_5478]
    jnz ?_4635
?_4634: push 5
    jmp ?_4678
?_4635: movsx eax, bl
    sub eax, 43
    jz ?_4637
    dec eax
    dec eax
    jz ?_4636
    sub eax, 3
    jne ?_4691
    jmp ?_4645
?_4636: push 2
    mov dword [ebp-28H], 32768
    pop eax
    jmp ?_4630
?_4637: and dword [ebp-28H], 00H
    push 2
    pop eax
    jmp ?_4630
?_4638: cmp bl, 49
    mov dword [ebp-10H], edx
    jl ?_4639
    cmp bl, 57
    jle ?_4632
?_4639: cmp bl, byte [?_5478]
    je ?_4653
    cmp bl, 43
    jz ?_4642
    cmp bl, 45
    jz ?_4642
    cmp bl, 48
    jz ?_4645
?_4640: cmp bl, 67
    jle ?_4691
    cmp bl, 69
    jle ?_4641
    cmp bl, 99
    jle ?_4691
    cmp bl, 101
    jg ?_4691
?_4641: push 6
    jmp ?_4678
?_4642: dec edi
    push 11
    jmp ?_4678
?_4643: cmp bl, 49
    jl ?_4644
    cmp bl, 57
    jle ?_4632
?_4644: cmp bl, byte [?_5478]
    je ?_4634
    cmp bl, 48
    jne ?_4681
?_4645: mov eax, edx
    jmp ?_4630
?_4646: mov dword [ebp-10H], edx
?_4647: cmp dword [?_5477], edx
    jle ?_4648
    movzx eax, bl
    push esi
    push eax
    call ?_4068
    pop ecx
    pop ecx
    push 1
    pop edx
    jmp ?_4649
?_4648: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, esi
?_4649: test eax, eax
    jz ?_4652
    cmp dword [ebp-4H], 25
    jnc ?_4650
    mov eax, dword [ebp-0CH]
    inc dword [ebp-4H]
    sub bl, 48
    inc dword [ebp-0CH]
    mov byte [eax], bl
    jmp ?_4651
?_4650: inc dword [ebp-8H]
?_4651: mov bl, byte [edi]
    inc edi
    jmp ?_4647
?_4652: cmp bl, byte [?_5478]
    jnz ?_4660
?_4653: mov eax, esi
    jmp ?_4630
?_4654: cmp dword [ebp-4H], 0
    mov dword [ebp-10H], edx
    mov dword [ebp-24H], edx
    jnz ?_4656
?_4655: cmp bl, 48
    jnz ?_4656
    dec dword [ebp-8H]
    mov bl, byte [edi]
    inc edi
    jmp ?_4655
?_4656: cmp dword [?_5477], edx
    jle ?_4657
    movzx eax, bl
    push esi
    push eax
    call ?_4068
    pop ecx
    pop ecx
    push 1
    pop edx
    jmp ?_4658
?_4657: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, esi
?_4658: test eax, eax
    jz ?_4660
    cmp dword [ebp-4H], 25
    jnc ?_4659
    mov eax, dword [ebp-0CH]
    inc dword [ebp-4H]
    sub bl, 48
    inc dword [ebp-0CH]
    dec dword [ebp-8H]
    mov byte [eax], bl
?_4659: mov bl, byte [edi]
    inc edi
    jmp ?_4656
?_4660: cmp bl, 43
    je ?_4642
    cmp bl, 45
    je ?_4642
    jmp ?_4640
?_4661: cmp dword [?_5477], edx
    mov dword [ebp-24H], edx
    jle ?_4662
    movzx eax, bl
    push esi
    push eax
    call ?_4068
    pop ecx
    pop ecx
    push 1
    pop edx
    jmp ?_4663
?_4662: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, esi
?_4663: test eax, eax
    je ?_4681
    mov eax, esi
    jmp ?_4673
?_4664: lea ecx, [edi-2H]
    cmp bl, 49
    mov dword [ebp+10H], ecx
    jl ?_4665
    cmp bl, 57
    jle ?_4671
?_4665: movsx eax, bl
    sub eax, 43
    jz ?_4677
    dec eax
    dec eax
    jz ?_4676
    sub eax, 3
    jne ?_4692
?_4666: push 8
    jmp ?_4678
?_4667: mov dword [ebp-20H], edx
?_4668: cmp bl, 48
    jnz ?_4669
    mov bl, byte [edi]
    inc edi
    jmp ?_4668
?_4669: cmp bl, 49
    jl ?_4691
    cmp bl, 57
    jg ?_4691
    jmp ?_4671
?_4670: cmp bl, 49
    jl ?_4674
    cmp bl, 57
    jg ?_4674
?_4671: push 9
?_4672: pop eax
?_4673: dec edi
    jmp ?_4630
?_4674: cmp bl, 48
    jnz ?_4681
    jmp ?_4666
?_4675: cmp dword [ebp+20H], 0
    jz ?_4679
    movsx eax, bl
    lea ecx, [edi-1H]
    sub eax, 43
    mov dword [ebp+10H], ecx
    jz ?_4677
    dec eax
    dec eax
    jne ?_4692
?_4676: or dword [ebp-18H], 0FFFFFFFFH
    push 7
    pop eax
    jmp ?_4630
?_4677: push 7
?_4678: pop eax
    jmp ?_4630
?_4679: push 10
    dec edi
    pop eax
?_4680: cmp eax, 10
    je ?_4693
    jmp ?_4630
?_4681: mov edi, dword [ebp+10H]
    jmp ?_4693
?_4682: mov dword [ebp-20H], 1
    xor esi, esi
?_4683: cmp dword [?_5477], 1
    jle ?_4684
    movzx eax, bl
    push 4
    push eax
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4685
?_4684: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, 04H
?_4685: test eax, eax
    jz ?_4687
    movsx ecx, bl
    lea eax, [esi+esi*4]
    lea esi, [ecx+eax*2-30H]
    cmp esi, 5200
    jg ?_4686
    mov bl, byte [edi]
    inc edi
    jmp ?_4683
?_4686: mov esi, 5201
?_4687: mov dword [ebp-1CH], esi
?_4688: cmp dword [?_5477], 1
    jle ?_4689
    movzx eax, bl
    push 4
    push eax
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4690
?_4689: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, 04H
?_4690: test eax, eax
    jz ?_4691
    mov bl, byte [edi]
    inc edi
    jmp ?_4688
?_4691: dec edi
    jmp ?_4693
?_4692: mov edi, ecx
?_4693: mov eax, dword [ebp+0CH]
    cmp dword [ebp-10H], 0
    mov dword [eax], edi
    je ?_4707
    push 24
    pop eax
    cmp dword [ebp-4H], eax
    jbe ?_4695
    cmp byte [ebp-45H], 5
    jl ?_4694
    inc byte [ebp-45H]
?_4694: mov dword [ebp-4H], eax
    mov eax, dword [ebp-0CH]
    dec eax
    inc dword [ebp-8H]
    jmp ?_4696
?_4695: mov eax, dword [ebp-0CH]
?_4696: cmp dword [ebp-4H], 0
    jbe ?_4706
?_4697: dec eax
    cmp byte [eax], 0
    jnz ?_4698
    dec dword [ebp-4H]
    inc dword [ebp-8H]
    jmp ?_4697
?_4698: lea eax, [ebp-40H]
    push eax
    lea eax, [ebp-5CH]
    push dword [ebp-4H]
    push eax
    call ?_4620
    mov eax, dword [ebp-1CH]
    xor ecx, ecx
    add esp, 12
    cmp dword [ebp-18H], ecx
    jge ?_4699
    neg eax
?_4699: add eax, dword [ebp-8H]
    cmp dword [ebp-20H], ecx
    jnz ?_4700
    add eax, dword [ebp+18H]
?_4700: cmp dword [ebp-24H], ecx
    jnz ?_4701
    sub eax, dword [ebp+1CH]
?_4701: cmp eax, 5200
    jle ?_4704
    mov dword [ebp-2CH], 1
?_4702: mov ebx, dword [ebp+10H]
    mov esi, dword [ebp+10H]
    mov eax, dword [ebp+10H]
    mov edx, dword [ebp+10H]
?_4703: cmp dword [ebp-2CH], 0
    jz ?_4708
    xor ebx, ebx
    mov eax, 32767
    mov esi, 2147483648
    xor edx, edx
    mov dword [ebp-14H], 2
    jmp ?_4709
?_4704: cmp eax, 4294962096
    jge ?_4705
    mov dword [ebp-30H], 1
    jmp ?_4702
?_4705: push dword [ebp+14H]
    push eax
    lea eax, [ebp-40H]
    push eax
    call ?_4805
    mov edx, dword [ebp-40H]
    mov ebx, dword [ebp-3EH]
    mov esi, dword [ebp-3AH]
    mov eax, dword [ebp-36H]
    add esp, 12
    jmp ?_4703
?_4706: xor edx, edx
    xor eax, eax
    xor esi, esi
    xor ebx, ebx
    jmp ?_4703
?_4707: xor edx, edx
    xor eax, eax
    xor esi, esi
    xor ebx, ebx
    mov dword [ebp-14H], 4
    jmp ?_4709
?_4708: cmp dword [ebp-30H], 0
    jz ?_4709
    xor edx, edx
    xor eax, eax
    xor esi, esi
    xor ebx, ebx
    mov dword [ebp-14H], 1
?_4709: mov ecx, dword [ebp+8H]
    or eax, dword [ebp-28H]
    pop edi
    mov dword [ecx+6H], esi
    mov dword [ecx+2H], ebx
    mov word [ecx+0AH], ax
    mov eax, dword [ebp-14H]
    pop esi
    mov word [ecx], dx
    pop ebx
    leave
    ret
?_4710:
    dd ?_4631
    dd ?_4638
    dd ?_4643
    dd ?_4646
    dd ?_4654
    dd ?_4661
    dd ?_4664
    dd ?_4670
    dd ?_4667
    dd ?_4682
    dd ?_4680
    dd ?_4675
?_4711: push ebp
    mov ebp, esp
    sub esp, 28
    mov eax, dword [ebp+10H]
    push ebx
    mov ebx, dword [ebp+1CH]
    push esi
    mov ecx, eax
    mov esi, 32767
    and ecx, 8000H
    and eax, esi
    test cx, cx
    push edi
    mov byte [ebp-1CH], -52
    mov byte [ebp-1BH], -52
    mov byte [ebp-1AH], -52
    mov byte [ebp-19H], -52
    mov byte [ebp-18H], -52
    mov byte [ebp-17H], -52
    mov byte [ebp-16H], -52
    mov byte [ebp-15H], -52
    mov byte [ebp-14H], -52
    mov byte [ebp-13H], -52
    mov byte [ebp-12H], -5
    mov byte [ebp-11H], 63
    mov dword [ebp-4H], 1
    mov edx, eax
    jz ?_4712
    mov byte [ebx+2H], 45
    jmp ?_4713
?_4712: mov byte [ebx+2H], 32
?_4713: mov edi, dword [ebp+0CH]
    test dx, dx
    jnz ?_4715
    test edi, edi
    jnz ?_4715
    cmp dword [ebp+8H], edi
    jnz ?_4715
?_4714: and word [ebx], 00H
    mov byte [ebx+2H], 32
    mov byte [ebx+3H], 1
    mov byte [ebx+4H], 48
    jmp ?_4743
?_4715: cmp dx, si
    jnz ?_4723
    mov eax, 2147483648
    mov word [ebx], 1
    cmp edi, eax
    jnz ?_4716
    cmp dword [ebp+8H], 0
    jz ?_4717
?_4716: test edi, 40000000H
    jnz ?_4717
    push ?_5003
    jmp ?_4722
?_4717: test cx, cx
    jz ?_4718
    cmp edi, -1073741824
    jnz ?_4718
    cmp dword [ebp+8H], 0
    jnz ?_4721
    push ?_5002
    jmp ?_4719
?_4718: cmp edi, eax
    jnz ?_4721
    cmp dword [ebp+8H], 0
    jnz ?_4721
    push ?_5001
?_4719: lea eax, [ebx+4H]
    push eax
    call ?_4074
    pop ecx
    mov byte [ebx+3H], 5
    pop ecx
?_4720: and dword [ebp-4H], 00H
    jmp ?_4738
?_4721: push ?_5000
?_4722: lea eax, [ebx+4H]
    push eax
    call ?_4074
    pop ecx
    mov byte [ebx+3H], 6
    pop ecx
    jmp ?_4720
?_4723: movzx eax, dx
    mov ecx, edi
    mov esi, eax
    shr ecx, 24
    imul eax, eax, 19728
    shr esi, 8
    and word [ebp-10H], 00H
    push 1
    lea ecx, [esi+ecx*2]
    mov word [ebp-6H], dx
    imul ecx, ecx, 77
    mov dword [ebp-0AH], edi
    lea esi, [ecx+eax-134312F4H]
    mov eax, dword [ebp+8H]
    sar esi, 16
    mov dword [ebp-0EH], eax
    movsx eax, si
    neg eax
    push eax
    lea eax, [ebp-10H]
    push eax
    call ?_4805
    add esp, 12
    cmp word [ebp-6H], 16383
    jc ?_4724
    lea eax, [ebp-1CH]
    inc esi
    push eax
    lea eax, [ebp-10H]
    push eax
    call ?_4781
    pop ecx
    pop ecx
?_4724: test byte [ebp+18H], 01H
    mov word [ebx], si
    jz ?_4725
    mov edi, dword [ebp+14H]
    movsx eax, si
    add edi, eax
    test edi, edi
    jg ?_4726
    jmp ?_4714
?_4725: mov edi, dword [ebp+14H]
?_4726: cmp edi, 21
    jle ?_4727
    push 21
    pop edi
?_4727: movzx esi, word [ebp-6H]
    sub esi, 16382
    and word [ebp-6H], 00H
    mov dword [ebp+1CH], 8
?_4728: lea eax, [ebp-10H]
    push eax
    call ?_4618
    dec dword [ebp+1CH]
    pop ecx
    jnz ?_4728
    test esi, esi
    jge ?_4730
    neg esi
    and esi, 0FFH
    jle ?_4730
?_4729: lea eax, [ebp-10H]
    push eax
    call ?_4619
    dec esi
    pop ecx
    jnz ?_4729
?_4730: lea ecx, [edi+1H]
    lea eax, [ebx+4H]
    test ecx, ecx
    mov dword [ebp+1CH], eax
    jle ?_4732
    mov dword [ebp+14H], ecx
?_4731: lea esi, [ebp-10H]
    lea edi, [ebp+8H]
    movsd
    movsd
    lea eax, [ebp-10H]
    push eax
    movsd
    call ?_4618
    lea eax, [ebp-10H]
    push eax
    call ?_4618
    lea eax, [ebp+8H]
    push eax
    lea eax, [ebp-10H]
    push eax
    call ?_4615
    lea eax, [ebp-10H]
    push eax
    call ?_4618
    mov al, byte [ebp-5H]
    mov ecx, dword [ebp+1CH]
    and byte [ebp-5H], 00H
    add esp, 20
    add al, 48
    inc dword [ebp+1CH]
    dec dword [ebp+14H]
    mov byte [ecx], al
    jnz ?_4731
    mov eax, dword [ebp+1CH]
?_4732: mov cl, byte [eax-1H]
    dec eax
    dec eax
    cmp cl, 53
    lea ecx, [ebx+4H]
    jl ?_4740
?_4733: cmp eax, ecx
    jc ?_4735
    cmp byte [eax], 57
    jnz ?_4734
    mov byte [eax], 48
    dec eax
    jmp ?_4733
?_4734: cmp eax, ecx
    jnc ?_4736
?_4735: inc eax
    inc word [ebx]
?_4736: inc byte [eax]
?_4737: sub al, bl
    sub al, 3
    mov byte [ebx+3H], al
    movsx eax, al
    and byte [eax+ebx+4H], 00H
?_4738: mov eax, dword [ebp-4H]
?_4739: pop edi
    pop esi
    pop ebx
    leave
    ret
?_4740: cmp eax, ecx
    jc ?_4742
    cmp byte [eax], 48
    jnz ?_4741
    dec eax
    jmp ?_4740
?_4741: cmp eax, ecx
    jnc ?_4737
?_4742: and word [ebx], 00H
    mov byte [ebx+2H], 32
    mov byte [ebx+3H], 1
    mov byte [ecx], 48
?_4743: and byte [ebx+5H], 00H
    push 1
    pop eax
    jmp ?_4739
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    push ebp
    mov ebp, esp
    push edi
    push esi
    push ebx
    mov esi, dword [ebp+0CH]
    mov edi, dword [ebp+8H]
    lea eax, [?_5588]
    cmp dword [eax+8H], 0
    jnz ?_4746
    mov al, -1
ALIGN 4
?_4744: or al, al
    jz ?_4745
    mov al, byte [esi]
    inc esi
    mov ah, byte [edi]
    inc edi
    cmp ah, al
    jz ?_4744
    sub al, 65
    cmp al, 26
    sbb cl, cl
    and cl, 20H
    add al, cl
    add al, 65
    xchg al, ah
    sub al, 65
    cmp al, 26
    sbb cl, cl
    and cl, 20H
    add al, cl
    add al, 65
    cmp al, ah
    jz ?_4744
    sbb al, al
    sbb al, -1
?_4745: movsx eax, al
    jmp ?_4753
?_4746: lock inc dword [?_5799]
    cmp dword [?_5798], 0
    jg ?_4747
    push 0
    jmp ?_4748
?_4747: lock dec dword [?_5799]
    push 19
    call ?_3610
    mov dword [esp], 1
?_4748: mov eax, 255
    xor ebx, ebx
    nop
?_4749: or al, al
    jz ?_4750
    mov al, byte [esi]
    inc esi
    mov bl, byte [edi]
    inc edi
    cmp al, bl
    jz ?_4749
    push eax
    push ebx
    call ?_4432
    mov ebx, eax
    add esp, 4
    call ?_4432
    add esp, 4
    cmp bl, al
    jz ?_4749
    sbb eax, eax
    sbb eax, -1
?_4750: mov ebx, eax
    pop eax
    or eax, eax
    jnz ?_4751
    lock dec dword [?_5799]
    jmp ?_4752
?_4751: push 19
    call ?_3615
    add esp, 4
?_4752: mov eax, ebx
?_4753: pop ebx
    pop esi
    pop edi
    leave
    ret
    push ebp
    mov ebp, esp
    push edi
    push esi
    push ebx
    mov ecx, dword [ebp+10H]
    or ecx, ecx
    je ?_4767
    mov esi, dword [ebp+8H]
    mov edi, dword [ebp+0CH]
    lea eax, [?_5588]
    cmp dword [eax+8H], 0
    jnz ?_4759
    mov bh, 65
    mov bl, 90
    mov dh, 32
ALIGN 4
?_4754: mov ah, byte [esi]
    or ah, ah
    mov al, byte [edi]
    jz ?_4757
    or al, al
    jz ?_4757
    inc esi
    inc edi
    cmp ah, bh
    jc ?_4755
    cmp ah, bl
    ja ?_4755
    add ah, dh
?_4755: cmp al, bh
    jc ?_4756
    cmp al, bl
    ja ?_4756
    add al, dh
?_4756: cmp ah, al
    jnz ?_4758
    dec ecx
    jnz ?_4754
?_4757: xor ecx, ecx
    cmp ah, al
    je ?_4767
?_4758: mov ecx, 4294967295
    jc ?_4767
    neg ecx
    jmp ?_4767
?_4759: lock inc dword [?_5799]
    cmp dword [?_5798], 0
    jg ?_4760
    push 0
    jmp ?_4761
?_4760: lock dec dword [?_5799]
    mov ebx, ecx
    push 19
    call ?_3610
    mov dword [esp], 1
    mov ecx, ebx
?_4761: xor eax, eax
    xor ebx, ebx
ALIGN 4
?_4762: mov al, byte [esi]
    or eax, eax
    mov bl, byte [edi]
    jz ?_4763
    or ebx, ebx
    jz ?_4763
    inc esi
    inc edi
    push ecx
    push eax
    push ebx
    call ?_4432
    mov ebx, eax
    add esp, 4
    call ?_4432
    add esp, 4
    pop ecx
    cmp eax, ebx
    jnz ?_4764
    dec ecx
    jnz ?_4762
?_4763: xor ecx, ecx
    cmp eax, ebx
    jz ?_4765
?_4764: mov ecx, 4294967295
    jc ?_4765
    neg ecx
?_4765: pop eax
    or eax, eax
    jnz ?_4766
    lock dec dword [?_5799]
    jmp ?_4767
?_4766: mov ebx, ecx
    push 19
    call ?_3615
    add esp, 4
    mov ecx, ebx
?_4767: mov eax, ecx
    pop ebx
    pop esi
    pop edi
    leave
    ret
